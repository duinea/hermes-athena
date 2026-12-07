import hashlib
import json
import os
from pathlib import Path
from uuid import UUID, uuid5

from fastapi import HTTPException

from packages.runtime.db import audit, dump, now, one, rows, tx, uid
from packages.runtime.jobs import enqueue, owned
from packages.transfer_contract import Article, Source, write_package

from .collector import checked, extract, fetch, links
from .discovery import DiscoveryError, discover


def source_view(row):
    return {**row, "domains": json.loads(row["domains"]), "active": bool(row["active"])}


def queue_url(cur, source_id, url):
    key = hashlib.sha256((source_id + "|" + url).encode()).hexdigest()
    cur.execute(
        "update jobs set dedupe_key=null where dedupe_key=:1 and state in ('done','failed')", [key]
    )
    return enqueue(cur, "collect", {"source_id": source_id, "url": url}, key)


def installation(cur):
    identity = one(cur, "select producer_id,dataset from producer_settings where singleton=1")
    if not identity or identity != {
        "producer_id": str(UUID(os.environ["PRODUCER_ID"])),
        "dataset": os.getenv("DATASET", "real"),
    }:
        raise ValueError("configuration_identity_conflict")
    return identity


def collect(job, payload):
    with tx() as cur:
        installation(cur)
        source = source_view(one(cur, "select * from sources where id=:i", i=payload["source_id"]))
    if not source["active"]:
        with owned(job, final=True):
            pass
        return
    try:
        final, content, http_modified = fetch(payload["url"], source["domains"])
        if job[1] == "discover":
            name, feed, urls = discover(final, content, source["domains"])
            with owned(job, final=True) as cur:
                current = source_view(one(cur, "select * from sources where id=:i for update", i=source["id"]))
                if not current["active"] or current["rss_url"] or current["domains"] != source["domains"]:
                    return
                for url in urls:
                    checked(url, current["domains"])
                    queue_url(cur, source["id"], url)
                cur.execute(
                    """update sources set name=:1,rss_url=:2,kind=:3,last_result=:4 where id=:5""",
                    [name if name and current["name"] == current["domains"][0][:150] else current["name"],
                     feed, "rss" if feed else "html", "rss_ok" if feed else "discovery_ok", source["id"]],
                )
            return
        if job[1] == "rss":
            with owned(job, final=True) as cur:
                for url in links(content, final, source["domains"]):
                    queue_url(cur, source["id"], url)
                cur.execute("update sources set last_result='rss_ok' where id=:1", [source["id"]])
            return
        data = extract(final, content, source["domains"])
        data["modified_at"] = data["modified_at"] or http_modified
        article_id = str(uuid5(UUID(source["id"]), data["canonical_url"]))
        revision_id = str(uuid5(UUID(article_id), data["text_sha256"]))
        article = Article(
            **data,
            original_url=payload["url"],
            article_id=article_id,
            revision_id=revision_id,
            source_id=source["id"],
            collected_at=now(),
        )
        with owned(job, final=True) as cur:
            cur.execute("select id from sources where id=:1 for update", [source["id"]])
            if not one(cur, "select id from revisions where id=:i", i=revision_id):
                if not one(cur, "select id from articles where id=:i", i=article_id):
                    cur.execute(
                        "insert into articles values(:1,:2,:3)",
                        [
                            article_id,
                            source["id"],
                            hashlib.sha256(data["canonical_url"].encode()).hexdigest(),
                        ],
                    )
                cur.execute(
                    "insert into revisions values(:1,:2,:3,:4,:5)",
                    [
                        revision_id,
                        article_id,
                        article.text_sha256,
                        article.model_dump_json(),
                        article.collected_at,
                    ],
                )
                cur.execute("insert into outbox(revision_id) values(:1)", [revision_id])
            cur.execute("update sources set last_result='article_ok' where id=:1", [source["id"]])
    except Exception as exc:
        reason = getattr(exc, "code", None) or type(exc).__name__
        if isinstance(exc, (ValueError, PermissionError)) and str(exc) in {
            "robots_denied", "robots_unavailable", "url_not_allowed", "non_public_address",
            "article_without_text", "redirect_limit", "fetch_limit", "invalid_feed",
        }:
            reason = str(exc)
            exc = DiscoveryError(reason)
        with owned(job) as cur:
            cur.execute(
                "update sources set last_result=:1 where id=:2", [reason, source["id"]]
            )
        raise exc


def queue_poll(cur, source_id, kind, url, minutes):
    key = kind + ":" + source_id
    cur.execute(
        "update jobs set dedupe_key=null where dedupe_key=:1 and state in ('done','failed')", [key]
    )
    job_id = enqueue(cur, kind, {"source_id": source_id, "url": url}, key)
    cur.execute(
        "update sources set next_poll=systimestamp+numtodsinterval(:1,'MINUTE') where id=:2",
        [minutes, source_id],
    )
    return job_id


def schedule():
    with tx() as cur:
        for src in rows(
            cur,
            """select s.id,s.rss_url,t.site_url,s.interval_minutes from sources s
            left join source_sites t on t.source_id=s.id
            where s.active=1 and (s.rss_url is not null or t.site_url is not null)
            and s.next_poll<=systimestamp for update of s.next_poll skip locked""",
        ):
            queue_poll(cur, src["id"], "rss" if src["rss_url"] else "discover",
                       src["rss_url"] or src["site_url"], src["interval_minutes"])


def start_export(cur, actor):
    # Lock only the selected outbox rows. Membership commits with job creation.
    cur.prefetchrows = 0
    cur.arraysize = 1
    cur.execute("""select revision_id from outbox where export_id is null order by revision_id
                   for update skip locked""")
    ids = [r[0] for r in cur.fetchmany(14)]
    if not ids:
        raise HTTPException(409, "Nicio versiune disponibilă pentru export")
    key = uid()
    identity = installation(cur)
    cur.execute("insert into exports(id,state) values(:1,'pending')", [key])
    cur.execute(
        "insert into export_identity values(:1,:2,:3,:4)",
        [key, identity["producer_id"], identity["dataset"], os.environ["KEY_ID"]],
    )
    cur.executemany("update outbox set export_id=:1 where revision_id=:2", [(key, i) for i in ids])
    sources = []
    for row in rows(
        cur,
        """select s.* from sources s where exists (select 1 from articles a join revisions r
         on r.article_id=a.id join outbox o on o.revision_id=r.id where a.source_id=s.id and o.export_id=:i)""",
        i=key,
    ):
        sources.append(
            Source(
                source_id=row["id"],
                name=row["name"],
                domains=json.loads(row["domains"]),
                rss_url=row["rss_url"],
                source_type=row["kind"],
            ).model_dump(mode="json")
        )
    cur.execute("update exports set source_snapshot=:1 where id=:2", [dump(sources), key])
    enqueue(cur, "export", {"id": key}, "export:" + key)
    audit(cur, actor, "export.reserve", key)
    return key


def package_file(key):
    return Path(os.environ["DATA_DIR"]) / (str(UUID(key)) + ".zip")


def export(job, payload):
    key = payload["id"]
    path = package_file(key)
    temp = path.with_suffix("." + job[3] + ".tmp")
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with tx() as cur:
            exp = one(
                cur,
                """select e.*,x.key_id,x.producer_id,x.dataset from exports e
                              join export_identity x on x.export_id=e.id where e.id=:i""",
                i=key,
            )
            if exp["state"] == "ready":
                with owned(job, final=True):
                    pass
                return
            cur.execute(
                """select r.body from revisions r join outbox o on r.id=o.revision_id
                          where o.export_id=:1 order by r.id""",
                [key],
            )
            key_id = exp["key_id"]
            write_package(
                temp,
                sources=(Source(**s) for s in json.loads(exp["source_snapshot"])),
                articles=(Article.model_validate_json(body) for (body,) in cur),
                producer_id=exp["producer_id"],
                package_id=key,
                key_id=key_id,
                dataset=exp["dataset"],
                private_key=Path(os.environ["KEY_DIR"]) / (key_id + ".pem"),
                created_at=exp["created_at"],
            )
        with owned(job, final=True) as cur:
            temp.replace(path)
            cur.execute("update exports set state='ready' where id=:1", [key])
            audit(cur, "worker", "export.ready", key)
    finally:
        temp.unlink(missing_ok=True)
