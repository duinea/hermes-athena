import hashlib
import json
import os
from pathlib import Path
from tempfile import TemporaryFile
from uuid import UUID, uuid5
from zipfile import ZipFile

from packages.runtime.db import audit, one, uid
from packages.runtime.jobs import enqueue, owned
from packages.transfer_contract import verify_package


def upload_path(key):
    return Path(os.environ["DATA_DIR"]) / (str(UUID(key)) + ".zip")


class ImportConflict(ValueError):
    code = "identity_conflict"


def import_file(job, payload):
    attempt = payload["id"]
    path = upload_path(attempt)
    try:
        # Only private staging files receive callbacks; no application reader can see these rows.
        with (
            TemporaryFile(mode="w+t", encoding="utf-8") as sources,
            TemporaryFile(mode="w+t", encoding="utf-8") as articles,
        ):
            manifest = verify_package(
                path,
                Path(os.environ["KEY_DIR"]),
                on_source=lambda s: sources.write(s.model_dump_json() + "\n"),
                on_article=lambda a: articles.write(a.model_dump_json() + "\n"),
            )
            with ZipFile(path) as archive:
                manifest_hash = hashlib.sha256(archive.read("manifest.json")).hexdigest()
            producer, package = str(manifest.producer_id), str(manifest.package_id)
            sources.seek(0)
            articles.seek(0)
            with owned(job, final=True) as cur:
                old = one(
                    cur,
                    "select * from batches where producer_id=:p and package_id=:k",
                    p=producer,
                    k=package,
                )
                if old and old["manifest_hash"] != manifest_hash:
                    raise ImportConflict()
                if not old:
                    publish(cur, manifest, manifest_hash, sources, articles)
                state = "duplicate" if old else "published"
                cur.execute(
                    "update imports set state=:1,producer_id=:2,package_id=:3,detail=null where id=:4",
                    [state, producer, package, attempt],
                )
                audit(cur, "worker", "import." + state, attempt)
    except Exception as exc:
        with owned(job) as cur:
            cur.execute(
                "update imports set state='error',detail=:1 where id=:2",
                [getattr(exc, "code", type(exc).__name__), attempt],
            )
        raise


def publish(cur, manifest, manifest_hash, sources, articles):
    batch = uid()
    producer = str(manifest.producer_id)
    cur.execute(
        """insert into batches(id,producer_id,package_id,dataset,manifest_hash,manifest,state)
                   values(:1,:2,:3,:4,:5,:6,'staged')""",
        [
            batch,
            producer,
            str(manifest.package_id),
            manifest.dataset,
            manifest_hash,
            manifest.model_dump_json(),
        ],
    )
    for line in sources:
        cur.execute(
            "insert into batch_sources values(:1,:2,:3)",
            [batch, json.loads(line)["source_id"], line.strip()],
        )
    new_docs = []
    for line in articles:
        data = json.loads(line)
        revision = data["revision_id"]
        key = str(uuid5(UUID(producer), revision))
        origin = one(
            cur,
            "select dataset,source_id,canonical_hash from document_origins where producer_id=:p and article_id=:a",
            p=producer,
            a=data["article_id"],
        )
        expected = dict(
            dataset=manifest.dataset,
            source_id=data["source_id"],
            canonical_hash=hashlib.sha256(data["canonical_url"].encode()).hexdigest(),
        )
        if origin is None:
            cur.execute(
                "insert into document_origins values(:1,:2,:3,:4,:5)",
                [
                    producer,
                    data["article_id"],
                    expected["dataset"],
                    expected["source_id"],
                    expected["canonical_hash"],
                ],
            )
        elif origin != expected:
            raise ImportConflict()
        digest = hashlib.sha256(line.strip().encode()).hexdigest()
        old = one(
            cur,
            "select record_hash,dataset from published_docs where producer_id=:p and revision_id=:r",
            p=producer,
            r=revision,
        )
        if old and (old["record_hash"] != digest or old["dataset"] != manifest.dataset):
            raise ImportConflict()
        if not old:
            from datetime import datetime

            cur.execute(
                """insert into doc_versions(id,batch_id,producer_id,revision_id,article_id,source_id,
               collected_at,content_hash,record_hash,body) values(:1,:2,:3,:4,:5,:6,:7,:8,:9,:10)""",
                [
                    key,
                    batch,
                    producer,
                    revision,
                    data["article_id"],
                    data["source_id"],
                    datetime.fromisoformat(data["collected_at"]),
                    data["text_sha256"],
                    digest,
                    line.strip(),
                ],
            )
            new_docs.append(key)
        cur.execute("insert into batch_docs values(:1,:2)", [batch, key])
    cur.execute("update batches set state='published' where id=:1", [batch])
    for key in new_docs:
        enqueue(cur, "analyze", {"id": key}, "initial:" + key)
