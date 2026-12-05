import json
from datetime import date
from typing import Literal
from uuid import UUID

from fastapi import Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from starlette.datastructures import UploadFile

from packages.runtime.api import analyst, base, user
from packages.runtime.db import audit, now, one, rows, tx, uid
from packages.runtime.jobs import enqueue
from packages.transfer_contract import MAX_ARCHIVE_BYTES

from .analysis import evaluate
from .identity import candidates, match_history
from .identity import router as identity_router
from .importer import upload_path
from .ontology import Reference
from .provider import ModelUnavailable, Ollama

app = base(
    "Athena",
    dict(
        documents="published_docs",
        imports="imports",
        entities="entities",
        claims="current_claims",
        jobs="jobs",
    ),
)
app.include_router(identity_router)
LATEST = """join assessments a on a.claim_id=c.id and not exists
    (select 1 from assessments later where later.claim_id=c.id and
     (later.created_at>a.created_at or (later.created_at=a.created_at and later.id>a.id)))"""


class UploadLimit:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["path"] != "/api/imports" or scope["method"] != "POST":
            return await self.app(scope, receive, send)
        size = 0

        async def limited():
            nonlocal size
            message = await receive()
            size += len(message.get("body", b""))
            if size > MAX_ARCHIVE_BYTES + 65536:
                raise HTTPException(413, "Arhivă prea mare")
            return message

        await self.app(scope, limited, send)


app.add_middleware(UploadLimit)


@app.post("/api/imports", status_code=202)
async def upload(request: Request, who=Depends(analyst)):
    key = uid()
    path = upload_path(key)
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        async with request.form(max_files=1, max_fields=0) as form:
            file = form.get("file")
            if not isinstance(file, UploadFile):
                raise HTTPException(422, "Lipsește pachetul")
            with path.open("xb") as out:
                while data := await file.read(65536):
                    if out.tell() + len(data) > MAX_ARCHIVE_BYTES:
                        raise HTTPException(413, "Arhivă prea mare")
                    out.write(data)
        with tx() as cur:
            cur.execute("insert into imports(id,state) values(:1,'pending')", [key])
            job = enqueue(cur, "import", {"id": key}, "import:" + key)
            audit(cur, who["username"], "import.upload", key)
    except BaseException:
        path.unlink(missing_ok=True)
        raise
    return {"id": key, "job_id": job}


@app.get("/api/imports")
def imports(who=Depends(user)):
    with tx() as cur:
        return rows(
            cur,
            "select i.*,state status from imports i order by created_at desc fetch first 200 rows only",
        )


@app.get("/api/documents")
def documents(who=Depends(user)):
    with tx() as cur:
        return rows(
            cur,
            """select id,producer_id,revision_id,article_id,source_id,imported_at,collected_at,dataset,
           analysis_state,analysis_state analysis_status,json_value(body,'$.title') title,content_hash,
           row_number() over(partition by producer_id,article_id order by collected_at desc,revision_id desc) version_rank
           from published_docs order by collected_at desc,revision_id desc fetch first 200 rows only""",
        )


def document_detail(cur, key):
    doc = one(cur, "select * from published_docs where id=:i", i=key)
    if not doc:
        raise HTTPException(404)
    counts = rows(
        cur,
        "select a.status,count(*) n from current_claims c "
        + LATEST
        + " where c.document_id=:i group by a.status",
        i=key,
    )
    src = one(
        cur,
        "select body from batch_sources where batch_id=:b and source_id=:s",
        b=doc["batch_id"],
        s=doc["source_id"],
    )
    return {
        **json.loads(doc.pop("body")),
        **doc,
        "source": json.loads(src["body"]),
        "assessment_counts": {r["status"]: r["n"] for r in counts},
        "runs": rows(
            cur,
            "select id,state,metadata,started_at,finished_at from analysis_runs where document_id=:i order by started_at desc fetch first 100 rows only",
            i=key,
        ),
    }


@app.get("/api/documents/{key}")
def document(key: UUID, who=Depends(user)):
    with tx() as cur:
        return document_detail(cur, str(key))


@app.post("/api/documents/{key}/analyze")
def analyze(key: UUID, who=Depends(analyst)):
    with tx() as cur:
        if not one(cur, "select id from published_docs where id=:i", i=str(key)):
            raise HTTPException(404)
        job = enqueue(cur, "analyze", {"id": str(key)})
        audit(cur, who["username"], "analysis.request", key)
        return {"id": job}


@app.get("/api/ai/status")
def ai_status(who=Depends(user)):
    provider = Ollama()
    try:
        return {"status": "available", **provider.metadata()}
    except ModelUnavailable:
        return {"status": "model_unavailable", "model": provider.model}
    finally:
        provider.client.close()


@app.get("/api/references")
def references(who=Depends(user)):
    with tx() as cur:
        return [
            {"id": r["id"], **json.loads(r["body"]), "reviewer": r["reviewer"]}
            for r in rows(
                cur,
                "select id,body,reviewer from reference_records order by created_at desc fetch first 200 rows only",
            )
        ]


@app.post("/api/references")
def add_ref(ref: Reference, who=Depends(analyst)):
    key = uid()
    with tx() as cur:
        cur.execute(
            """insert into reference_records(id,dataset,record_key,snapshot,subject_key,predicate,body,reviewer)
                    values(:1,:2,:3,:4,:5,:6,:7,:8)""",
            [
                key,
                ref.dataset,
                ref.record_key,
                ref.snapshot,
                ref.subject_key,
                ref.predicate,
                ref.model_dump_json(),
                who["username"],
            ],
        )
        # Stream candidate IDs; a second cursor inserts idempotent jobs in the same transaction.
        with cur.connection.cursor() as candidates:
            candidates.execute(
                """select c.id from current_claims c join entities e on e.id=c.subject_id
                  where e.dataset=:d and c.predicate=:p""",
                d=ref.dataset,
                p=ref.predicate,
            )
            for (claim_id,) in candidates:
                enqueue(
                    cur, "reassess", {"claim_id": claim_id, "trigger": key}, key + ":" + claim_id
                )
        audit(cur, who["username"], "reference.create", key)
    return {"id": key}


@app.get("/api/entities")
def entities(q: str = Query("", max_length=200), who=Depends(user)):
    with tx() as cur:
        return rows(
            cur,
            """select id,label,entity_type as "type",dataset from entities
               where :q is null or instr(lower(label),lower(:q))>0 or instr(lower(aliases),lower(:q))>0
               order by label,id fetch first 50 rows only""",
            q=q,
        )


@app.get("/api/entities/{key}")
def entity(key: UUID, who=Depends(user)):
    with tx() as cur:
        row = one(cur, "select * from entities where id=:i", i=str(key))
        if not row:
            raise HTTPException(404)
        return {
            **row,
            "type": row["entity_type"],
            "aliases": json.loads(row["aliases"]),
            "identifiers": json.loads(row["identifiers"]),
            "candidates": candidates(cur, row),
            "match_history": match_history(cur, str(key)),
        }


@app.get("/api/graph")
def graph(
    entity_id: UUID,
    offset: int = Query(0, ge=0, le=50000),
    limit: int = Query(25, ge=1, le=100),
    predicate: str = Query("", max_length=40),
    entity_type: str = Query("", max_length=24),
    status: str = Query("", max_length=32),
    provenance: str = Query("", max_length=200),
    from_date: date | None = None,
    to_date: date | None = None,
    who=Depends(user),
):
    key = str(entity_id)
    with tx() as cur:
        root = one(cur, 'select id,label,entity_type as "type" from entities where id=:i', i=key)
        if not root:
            raise HTTPException(404)
        query = (
            """select c.id,c.subject_id,c.object_id,c.predicate,a.status,s.label sl,s.entity_type st,
           t.label tl,t.entity_type tt,json_value(c.body,'$.amount') amount,json_value(c.body,'$.currency') currency,
           json_value(c.body,'$.modality') modality,json_value(c.body,'$.negated') negated,
           json_value(c.body,'$.attribution') attribution,c.review_state
           from current_claims c join entities s on s.id=c.subject_id left join entities t on t.id=c.object_id
           join published_docs d on d.id=c.document_id """
            + LATEST
            + """
           where (c.subject_id=:i or c.object_id=:i) and (:pred is null or c.predicate=:pred)
           and (:typ is null or case when c.subject_id=:i then t.entity_type else s.entity_type end=:typ)
           and (:stat is null or a.status=:stat) and (:prov is null or d.source_id=:prov or d.producer_id=:prov or d.dataset=:prov)
           and (:since is null or json_value(c.body,'$.event_date')>=:since)
           and (:until is null or json_value(c.body,'$.event_date')<=:until)
           and not exists (select 1 from reviews v where v.claim_id=c.id and v.decision='rejected'
                and not exists(select 1 from reviews w where w.claim_id=c.id and (w.created_at>v.created_at or
                (w.created_at=v.created_at and w.id>v.id))))
           order by c.id offset :off rows fetch next :lim rows only"""
        )
        records = rows(
            cur,
            query,
            i=key,
            pred=predicate,
            typ=entity_type,
            stat=status,
            prov=provenance,
            since=from_date and from_date.isoformat(),
            until=to_date and to_date.isoformat(),
            off=offset,
            lim=limit + 1,
        )
        nodes = {key: root}
        edges = []
        for r in records[:limit]:
            sub = r["subject_id"]
            target = r["object_id"] or "value:" + r["id"]
            nodes[sub] = dict(id=sub, label=r["sl"], type=r["st"])
            nodes[target] = dict(
                id=target,
                label=r["tl"] or " ".join(filter(None, [r["amount"], r["currency"]])),
                type=r["tt"] or "VALUE",
            )
            edges.append(
                dict(
                    id=r["id"],
                    source=sub,
                    target=target,
                    predicate=r["predicate"],
                    status=r["status"],
                    modality=r["modality"],
                    negated=r["negated"] == "true",
                    attribution=r["attribution"],
                    review_state=r["review_state"],
                )
            )
        return dict(nodes=list(nodes.values()), edges=edges, truncated=len(records) > limit)


@app.get("/api/claims/{key}")
def inspector(key: UUID, who=Depends(user)):
    with tx() as cur:
        c = one(cur, "select * from claims where id=:i", i=str(key))
        if not c:
            raise HTTPException(404)
        versions = rows(
            cur,
            "select id,status,cutoff,created_at,body from assessments where claim_id=:i order by created_at desc,id desc fetch first 100 rows only",
            i=str(key),
        )
        latest = json.loads(versions[0]["body"])
        refs = []
        for rid in latest["reference_ids"]:
            r = one(cur, "select body,reviewer from reference_records where id=:i", i=rid)
            refs.append({"id": rid, **json.loads(r["body"]), "reviewer": r["reviewer"]})
        evidence = rows(
            cur,
            'select id,document_id,quote,start_pos as "start",end_pos as "end" from evidence where claim_id=:i',
            i=str(key),
        )
        return dict(
            claim={**json.loads(c.pop("body")), **c},
            assessment=latest,
            evidence=evidence,
            document=document_detail(cur, c["document_id"]),
            references=refs,
            history=[{**json.loads(v.pop("body")), **v} for v in versions],
        )


@app.get("/api/reviews")
def pending(who=Depends(user)):
    with tx() as cur:
        return rows(
            cur,
            """select c.id,c.id claim_id,c.predicate,c.review_state,json_value(c.body,'$.quote') quote,
             e.label subject from current_claims c join entities e on e.id=c.subject_id where c.review_state='NEEDS_REVIEW'
             order by c.id fetch first 200 rows only""",
        )


class Decision(BaseModel):
    claim_id: UUID
    decision: Literal["accepted", "rejected"]
    reason: str = Field(min_length=3, max_length=900)


@app.post("/api/reviews")
def review(data: Decision, who=Depends(analyst)):
    key, claim_id = uid(), str(data.claim_id)
    with tx() as cur:
        cur.execute("update claims set review_state='REVIEWED' where id=:1", [claim_id])
        if not cur.rowcount:
            raise HTTPException(404)
        cur.execute(
            "insert into reviews(id,claim_id,decision,reason,actor) values(:1,:2,:3,:4,:5)",
            [key, claim_id, data.decision, data.reason, who["username"]],
        )
        evaluate(cur, claim_id, key, now())
        audit(cur, who["username"], "claim.review", claim_id)
    return {"id": key}
