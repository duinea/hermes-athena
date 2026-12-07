import json
from uuid import NAMESPACE_URL, uuid5

from packages.runtime.db import dump, now, one, uid
from packages.runtime.jobs import owned

from .identity import matched_identifier
from .ontology import Statement
from .provider import PROMPT_VERSION, SETTINGS, InvalidExtraction, Ollama, grounded
from .scoring import LocalReferences, assess
from .semantics import verified_sentence


def entity_id(dataset, doc_id, entity, span):
    # A name alone never joins people, including homonyms in different passages.
    identity = ("identifier", entity.identifier) if entity.identifier else ("mention", doc_id, span)
    return str(uuid5(NAMESPACE_URL, dump([dataset, entity.type, identity])))


def save_entity(cur, run, doc, pair):
    entity, span = pair
    key = entity_id(doc["dataset"], doc["id"], entity, span)
    if not one(cur, "select id from entities where id=:i", i=key):
        cur.execute(
            "insert into entities values(:1,:2,:3,:4,:5,:6)",
            [
                key,
                doc["dataset"],
                entity.label,
                entity.type,
                dump(entity.aliases),
                dump([entity.identifier] if entity.identifier else []),
            ],
        )
    mention = str(uuid5(NAMESPACE_URL, dump([run, key, span])))
    if not one(cur, "select id from mentions where id=:i", i=mention):
        cur.execute(
            "insert into mentions values(:1,:2,:3,:4,:5,:6)",
            [mention, key, run, *span, entity.mention],
        )
    return key


def evaluate(cur, claim_id, trigger, cutoff):
    if one(
        cur,
        "select id from assessments where claim_id=:i and trigger_key=:k",
        i=claim_id,
        k=trigger,
    ):
        return
    row = one(
        cur,
        """select c.body,c.subject_id,c.object_id,s.identifiers sk,s.label,s.entity_type,t.identifiers tk,t.label target_label,d.dataset,d.content_hash,
          (select max(decision) keep(dense_rank last order by created_at,id) from reviews where claim_id=c.id) decision
          from claims c join published_docs d on c.document_id=d.id join entities s on s.id=c.subject_id
          left join entities t on t.id=c.object_id where c.id=:i""",
        i=claim_id,
    )
    claim = Statement.model_validate_json(row["body"])
    sub = matched_identifier(cur, row["subject_id"], row["sk"])
    obj = matched_identifier(cur, row["object_id"], row["tk"])
    refs = LocalReferences(cur).lookup(
        row["dataset"],
        sub,
        row["entity_type"],
        row["label"],
        claim.predicate,
        claim.event_date,
        cutoff,
    )
    semantic = row["decision"]
    if semantic is None and verified_sentence(claim, row["label"], row["target_label"], sub, obj):
        semantic = "rule_ro_1"
    result = assess(
        claim,
        sub,
        obj,
        row["dataset"],
        row["content_hash"],
        refs,
        semantic in {"accepted", "rule_ro_1"},
    )
    result["semantic_review"] = semantic or "pending"
    cur.execute(
        """insert into assessments(id,claim_id,policy_version,status,body,cutoff,trigger_key)
                   values(:1,:2,:3,:4,:5,:6,:7)""",
        [uid(), claim_id, "baseline-1", result["status"], dump(result), cutoff, trigger],
    )


def analyze(job, payload):
    with owned(job) as cur:
        if one(cur, "select id from analysis_runs where job_id=:j and state='done'", j=job[0]):
            cur.execute(
                "update jobs set state='done',finished_at=systimestamp where id=:1", [job[0]]
            )
            return
        cur.execute(
            """update analysis_runs set state='interrupted',finished_at=systimestamp
                       where job_id=:1 and state='running'""",
            [job[0]],
        )
        attempt = one(cur, "select attempts from jobs where id=:i", i=job[0])["attempts"]
        doc = one(cur, "select * from published_docs where id=:i", i=payload["id"])
        run = uid()
        cur.execute(
            "insert into analysis_runs(id,document_id,job_id,attempt,state) values(:1,:2,:3,:4,'running')",
            [run, doc["id"], job[0], attempt],
        )
        cur.execute("update doc_versions set analysis_state='running' where id=:1", [doc["id"]])
    provider = Ollama()
    metadata = {
        "model": provider.model,
        "schema_version": "1",
        "prompt_version": PROMPT_VERSION,
        "settings": SETTINGS,
    }
    try:
        metadata = provider.metadata()
        text = json.loads(doc["body"])["text"]
        results = []
        mentions = {}

        def remember(entity, span):
            key = entity_id(doc["dataset"], doc["id"], entity, span)
            mentions[(key, span)] = (entity, span)
            if len(mentions) > 2500:
                raise InvalidExtraction("document_mention_limit")

        for item in grounded(provider, text, on_entity=remember):
            if len(results) >= 500:
                raise InvalidExtraction("document_claim_limit")
            results.append(item)
        with owned(job, final=True) as cur:
            cutoff = now()
            for pair in mentions.values():
                save_entity(cur, run, doc, pair)
            for claim, span, sub, obj in results:
                subject = entity_id(doc["dataset"], doc["id"], *sub)
                target = entity_id(doc["dataset"], doc["id"], *obj) if obj else None
                key = uid()
                cur.execute(
                    """insert into claims(id,run_id,document_id,subject_id,object_id,predicate,body)
                         values(:1,:2,:3,:4,:5,:6,:7)""",
                    [
                        key,
                        run,
                        doc["id"],
                        subject,
                        target,
                        claim.predicate,
                        claim.model_dump_json(),
                    ],
                )
                cur.execute(
                    "insert into evidence values(:1,:2,:3,:4,:5,:6)",
                    [uid(), key, doc["id"], claim.quote, *span],
                )
                if claim.amount is not None:
                    cur.execute(
                        "insert into claim_amounts values(:1,:2,:3,:4)",
                        [key, claim.amount, claim.currency, claim.vat],
                    )
                evaluate(cur, key, "initial", cutoff)
            cur.execute(
                "update analysis_runs set state='done',metadata=:1,finished_at=systimestamp where id=:2",
                [dump(metadata), run],
            )
            cur.execute("update doc_versions set analysis_state='done' where id=:1", [doc["id"]])
    except Exception as exc:
        state = getattr(exc, "code", "analysis_error")
        with owned(job) as cur:
            cur.execute(
                "update analysis_runs set state=:1,metadata=:2,finished_at=systimestamp where id=:3",
                [state, dump(metadata), run],
            )
            cur.execute("update doc_versions set analysis_state=:1 where id=:2", [state, doc["id"]])
        raise
    finally:
        provider.client.close()


def reassess(job, payload):
    with owned(job, final=True) as cur:
        evaluate(cur, payload["claim_id"], payload["trigger"], now())
