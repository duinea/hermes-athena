"""Oracle Hermes integration with explicit in-memory HTML input at the network boundary."""

import json
import os
from uuid import uuid4

import pytest

pytestmark = pytest.mark.skipif(
    os.getenv("RUN_HERMES_ORACLE") != "1",
    reason="requires migrated disposable Hermes demo Oracle pod",
)


def test_collected_revisions_and_outbox(monkeypatch):
    from apps.hermes.backend.main import SourceForm, save
    from apps.hermes.backend.service import collect
    from packages.runtime.db import rows, tx

    if not os.environ.get("DATASET", "").startswith("demo:"):
        pytest.fail("Use a dedicated Hermes demo release")
    source = str(uuid4())
    url = "https://example.invalid/oracle-integration"
    with tx() as cur:
        save(cur, source, SourceForm(name="Test Oracle", domains=["example.invalid"]))
    for version in ("inițială", "corectată", "corectată"):
        html = (
            '<html lang="ro"><head><title>Test</title></head><body><article><p>'
            + "Comisia a publicat versiunea "
            + version
            + " a documentului de cercetare."
            + "</p></article></body></html>"
        ).encode()
        monkeypatch.setattr(
            "apps.hermes.backend.service.fetch", lambda _url, _domains: (url, html, None)
        )
        job_id, token = str(uuid4()), str(uuid4())
        with tx() as cur:
            cur.execute(
                """insert into jobs(id,kind,payload,state,attempts,owner_token,lease_until)
                 values(:1,'collect','{}','running',1,:2,systimestamp+interval '2' minute)""",
                [job_id, token],
            )
            cur.execute("insert into job_attempts(id,job_id) values(:1,:2)", [token, job_id])
        collect((job_id, "collect", {}, token), {"source_id": source, "url": url})
    with tx() as cur:
        revisions = rows(
            cur,
            """select r.body,o.revision_id from revisions r join articles a on a.id=r.article_id
               join outbox o on o.revision_id=r.id where a.source_id=:s order by r.collected_at""",
            s=source,
        )
        assert len(revisions) == 2
        records = [json.loads(r["body"]) for r in revisions]
        assert records[0]["text_sha256"] != records[1]["text_sha256"]
        assert records[0]["source_id"] == records[1]["source_id"] == source
        assert records[0]["article_id"] == records[1]["article_id"]
        assert "inițială" in records[0]["text"] and "corectată" in records[1]["text"]
