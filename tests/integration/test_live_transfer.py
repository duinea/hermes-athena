"""Operator-side acceptance test against two port-forwarded UIs and their Oracle workers."""

import hashlib
import json
import os
import time
from urllib.parse import urlsplit
from uuid import uuid4

import httpx
import pytest

pytestmark = pytest.mark.skipif(
    os.getenv("RUN_CLUSTER_TRANSFER") != "1",
    reason="requires two deployed releases, provisioned accounts and an authorized public article",
)


def wait_for(client, path, predicate, seconds=300):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        for record in client.get(path).raise_for_status().json():
            if predicate(record):
                return record
        time.sleep(2)
    raise AssertionError("deadline: " + path)


def test_article_roundtrip(tmp_path):
    url = os.environ["ACCEPTANCE_ARTICLE_URL"]
    hermes = httpx.Client(
        base_url=os.getenv("HERMES_UI", "http://127.0.0.1:8101") + "/api/",
        auth=(os.environ["HERMES_ACCOUNT"], os.environ["HERMES_PASSWORD"]),
        trust_env=False,
    )
    athena = httpx.Client(
        base_url=os.getenv("ATHENA_UI", "http://127.0.0.1:8102") + "/api/",
        auth=(os.environ["ATHENA_ACCOUNT"], os.environ["ATHENA_PASSWORD"]),
        trust_env=False,
    )
    with hermes, athena:
        src = (
            hermes.post(
                "sources",
                json=dict(
                    name="Acceptanță " + str(uuid4()),
                    domains=[urlsplit(url).hostname],
                    active=True,
                    kind="html",
                    interval_minutes=120,
                ),
            )
            .raise_for_status()
            .json()["id"]
        )
        started = time.monotonic()
        job = (
            hermes.post("collect", json=dict(source_id=src, url=url))
            .raise_for_status()
            .json()["id"]
        )
        state = wait_for(
            hermes, "jobs", lambda r: r["id"] == job and r["state"] in {"done", "failed"}
        )
        assert state["state"] == "done", state["error_code"]
        collection_seconds = time.monotonic() - started
        revisions = hermes.get("articles").raise_for_status().json()
        article = next(
            detail
            for row in revisions
            if (detail := hermes.get("articles/" + row["id"]).raise_for_status().json())[
                "source_id"
            ]
            == src
        )
        started = time.monotonic()
        package = hermes.post("exports").raise_for_status().json()["id"]
        wait_for(hermes, "exports", lambda r: r["id"] == package and r["state"] == "ready")
        transferred = tmp_path / (package + ".zip")
        transferred.write_bytes(
            hermes.get("exports/" + package + "/download").raise_for_status().content
        )
        export_seconds = time.monotonic() - started
        before = None
        stable_claims = None
        started = time.monotonic()
        for attempt in range(3):
            with transferred.open("rb") as stream:
                request = (
                    athena.post(
                        "imports", files={"file": (transferred.name, stream, "application/zip")}
                    )
                    .raise_for_status()
                    .json()
                )
            state = wait_for(
                athena,
                "imports",
                lambda r: r["id"] == request["id"]
                and r["state"] in {"published", "duplicate", "error"},
            )
            assert state["state"] == ("published" if attempt == 0 else "duplicate"), state
            docs = athena.get("documents").raise_for_status().json()
            ids = [d["id"] for d in docs if d["revision_id"] == article["revision_id"]]
            assert len(ids) == 1
            if before is not None:
                assert before == ids
            before = ids
            if os.getenv("REQUIRE_POD_ANALYSIS") == "1":
                wait_for(
                    athena,
                    "documents",
                    lambda d: d["id"] == ids[0] and d["analysis_state"] == "done",
                    seconds=1800,
                )
                analyzed = athena.get("documents/" + ids[0]).raise_for_status().json()
                snapshot = (
                    analyzed["assessment_counts"],
                    [r["id"] for r in analyzed["runs"] if r["state"] == "done"],
                )
                if stable_claims is None:
                    stable_claims = snapshot
                assert snapshot == stable_claims and len(snapshot[1]) == 1
        imported = athena.get("documents/" + before[0]).raise_for_status().json()
        assert imported["text"] == article["text"]
        assert hashlib.sha256(imported["text"].encode()).hexdigest() == article["text_sha256"]
        print(
            json.dumps(
                dict(
                    collection_seconds=collection_seconds,
                    export_seconds=export_seconds,
                    triple_import_seconds=time.monotonic() - started,
                )
            )
        )
