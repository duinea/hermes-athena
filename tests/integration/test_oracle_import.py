"""Run in the Athena namespace on the disposable lab database, with the Athena app identity."""

import hashlib
import os
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest

from apps.athena.backend.importer import ImportConflict, publish
from packages.runtime.db import one, tx
from packages.transfer_contract import Article, Source

pytestmark = pytest.mark.skipif(
    os.getenv("RUN_ATHENA_ORACLE") != "1", reason="requires migrated Athena Oracle pod"
)


def test_atomic_crash_and_reverse_order():
    # An injected read failure after one article must roll back batch, documents and jobs.
    from io import StringIO

    from packages.transfer_contract.models import Counts, FileEntry, Manifest

    producer, article_id, source_id = (uuid4() for _ in range(3))
    src = Source(
        source_id=source_id, name="Sintetic", domains=["example.invalid"], source_type="html"
    )
    at = datetime.now(timezone.utc).replace(microsecond=500000)

    def article(timestamp, text):
        return Article(
            article_id=article_id,
            revision_id=uuid4(),
            source_id=source_id,
            original_url="https://example.invalid/a",
            canonical_url="https://example.invalid/a",
            title="Sintetic",
            text=text,
            text_sha256=hashlib.sha256(text.encode()).hexdigest(),
            collected_at=timestamp,
            parser_version="test",
        )

    old, new = (
        article(at - timedelta(microseconds=100), "Versiunea inițială."),
        article(at, "Versiunea corectată."),
    )

    def insert(lines):
        m = Manifest(
            schema_version=1,
            producer_id=producer,
            package_id=uuid4(),
            created_at=at,
            key_id="test",
            dataset="demo:restart",
            counts=Counts(sources=1, articles=1),
            files=[
                FileEntry(path=p, size=1, sha256="0" * 64)
                for p in ("sources.jsonl", "articles.jsonl")
            ],
        )
        with tx() as cur:
            publish(cur, m, "0" * 64, StringIO(src.model_dump_json()), lines)

    def crash():
        yield new.model_dump_json()
        raise RuntimeError("controlled interruption")

    with pytest.raises(RuntimeError, match="controlled interruption"):
        insert(crash())
    with tx() as cur:
        assert (
            one(cur, "select count(*) n from published_docs where producer_id=:p", p=str(producer))[
                "n"
            ]
            == 0
        )
    for record in (new, old, new):
        insert([record.model_dump_json()])
    with tx() as cur:
        assert (
            one(cur, "select count(*) n from published_docs where producer_id=:p", p=str(producer))[
                "n"
            ]
            == 2
        )
        assert one(
            cur,
            "select revision_id from published_docs where producer_id=:p order by collected_at desc fetch first 1 row only",
            p=str(producer),
        )["revision_id"] == str(new.revision_id)
    with pytest.raises(ImportConflict):
        insert([new.model_copy(update={"title": "Alt conținut"}).model_dump_json()])
    with pytest.raises(ImportConflict):
        insert(
            [
                new.model_copy(
                    update={"revision_id": uuid4(), "canonical_url": "https://example.invalid/b"}
                ).model_dump_json()
            ]
        )
    with tx() as cur:
        jobs = one(
            cur,
            """select count(*) n from jobs j join published_docs d on j.dedupe_key='initial:'||d.id
                       where d.producer_id=:p""",
            p=str(producer),
        )
        assert jobs["n"] == 2
