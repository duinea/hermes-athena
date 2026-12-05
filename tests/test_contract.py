import hashlib
import json
import stat
import warnings
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

import pytest
from cryptography.hazmat.primitives import serialization
from pydantic import ValidationError

from packages.transfer_contract import (
    Article,
    ContractError,
    Manifest,
    Source,
    archive,
    verify_package,
    write_package,
)
from packages.transfer_contract.keys import generate_keys

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def bundle(tmp_path):
    scenario = json.loads((ROOT / "fixtures/transfer/scenario.json").read_text(encoding="utf-8"))
    private, public = generate_keys(tmp_path / "hermes", tmp_path / "athena", "demo-v1")
    source = Source(**scenario["source"])
    articles = [
        Article(
            **rev,
            text_sha256=hashlib.sha256(rev["text"].encode("utf-8")).hexdigest(),
            article_id=scenario["article_id"],
            source_id=source.source_id,
            original_url=scenario["url"],
            canonical_url=scenario["url"],
            title="Contract demonstrativ",
            language="ro",
            parser_version="fixture/1",
        )
        for rev in scenario["versions"]
    ]
    config = dict(
        sources=[source],
        articles=articles,
        producer_id=scenario["producer_id"],
        package_id=scenario["package_id"],
        key_id="demo-v1",
        dataset=scenario["dataset"],
        private_key=private,
        created_at="2025-03-03T12:00:00Z",
    )
    path = tmp_path / "transfer.zip"
    manifest = write_package(path, **config)
    return path, public.parent, config, manifest


def rewrite(path, mutate):
    with ZipFile(path) as src:
        entries = [(info, src.read(info)) for info in src.infolist()]
    with ZipFile(path, "w") as dest:
        for info, data in entries:
            for entry, content in mutate(info, data):
                dest.writestr(entry, content)


def signed_manifest(bundle, mutate):
    path, _, config, _ = bundle
    with ZipFile(path) as src:
        manifest = json.loads(src.read("manifest.json"))
    mutate(manifest)
    raw = json.dumps(manifest, indent=1).encode()
    key = serialization.load_pem_private_key(config["private_key"].read_bytes(), password=None)
    updated = {"manifest.json": raw, "signature.sig": key.sign(raw)}
    rewrite(path, lambda info, data: [(info, updated.get(info.filename, data))])


def test_offline_round_trip(bundle):
    path, trust, config, original = bundle
    sources, articles = [], []
    checked = verify_package(path, trust, on_source=sources.append, on_article=articles.append)
    assert checked == original
    assert sources == config["sources"] and articles == config["articles"]
    assert articles[0].published_at is None and articles[0].text.startswith("📄")
    assert articles[0].revision_id != articles[1].revision_id
    assert articles[0].article_id == articles[1].article_id
    assert verify_package(path, trust) == checked
    signed_manifest(bundle, lambda m: None)
    assert (
        verify_package(path, trust) == checked
    )  # Signature covers exact bytes, independent of JSON layout.


@pytest.mark.parametrize(
    "target", ["signature.sig", "manifest.json", "articles.jsonl", "sources.jsonl"]
)
def test_altered_member_rejected(bundle, target):
    path, trust, _, _ = bundle

    def mutate(info, data):
        if info.filename == target:
            if target == "manifest.json":
                data += b" "
            elif target == "signature.sig":
                data = bytes([data[0] ^ 1]) + data[1:]
            else:
                data = data.replace(b"test", b"TEST").replace(b"Meridian", b"MERIDIAN")
        return [(info, data)]

    rewrite(path, mutate)
    with pytest.raises(ContractError):
        verify_package(path, trust)


def test_trust_selection(bundle, tmp_path):
    path, _, _, _ = bundle
    with pytest.raises(ContractError, match="unknown_key"):
        verify_package(path, tmp_path / "empty")
    _, other = generate_keys(tmp_path / "other-private", tmp_path / "other-trust", "demo-v1")
    with pytest.raises(ContractError, match="invalid_signature"):
        verify_package(path, other.parent)


@pytest.mark.parametrize(
    "change",
    ["version", "bool_version", "count", "offset", "numeric_date", "files", "hash", "extra"],
)
def test_authenticated_invalid_manifest(bundle, change):
    path, trust, _, _ = bundle

    def mutate(m):
        if change == "version":
            m["schema_version"] = 2
        elif change == "bool_version":
            m["schema_version"] = True
        elif change == "count":
            m["counts"]["articles"] += 1
        elif change == "offset":
            m["created_at"] = "2025-01-01T12:00:00+02:00"
        elif change == "numeric_date":
            m["created_at"] = "0"
        elif change == "files":
            m["files"][1] = m["files"][0]
        elif change == "hash":
            m["files"][1]["sha256"] = "0" * 64
        else:
            m["execute"] = "disabled"

    signed_manifest(bundle, mutate)
    with pytest.raises(ContractError):
        verify_package(path, trust)


@pytest.mark.parametrize(
    "kind", ["relative", "absolute", "backslash", "extra", "duplicated", "link", "compressed"]
)
def test_archive_profile(bundle, kind):
    path, trust, _, _ = bundle

    def mutate(info, data):
        if info.filename != "articles.jsonl":
            return [(info, data)]
        if kind in {"relative", "absolute", "backslash"}:
            names = {
                "relative": "../articles.jsonl",
                "absolute": "/articles.jsonl",
                "backslash": "a\\articles.jsonl",
            }
            return [(names[kind], data)]
        if kind == "duplicated":
            return [(info, data), ("articles.jsonl", data)]
        if kind == "extra":
            return [(info, data), ("public.pem", b"untrusted")]
        if kind == "link":
            info.create_system = 3
            info.external_attr = (stat.S_IFLNK | 0o777) << 16
        else:
            info.compress_type = ZIP_DEFLATED
        return [(info, data)]

    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UserWarning)
        rewrite(path, mutate)
    with pytest.raises(ContractError):
        verify_package(path, trust)


@pytest.mark.parametrize(
    "kind", ["unknown_source", "duplicate_revision", "duplicate_source", "article_origin"]
)
def test_invalid_export_preserves_ready_file(bundle, kind):
    path, _, config, _ = bundle
    previous = path.read_bytes()
    articles = config["articles"]
    if kind == "unknown_source":
        config["articles"] = [articles[0].model_copy(update={"source_id": articles[0].article_id})]
    elif kind == "duplicate_revision":
        config["articles"] = articles * 2
    elif kind == "duplicate_source":
        config["sources"] *= 2
    else:
        config["articles"] = [
            articles[0],
            articles[1].model_copy(update={"canonical_url": "https://new.example/"}),
        ]
    with pytest.raises(ContractError):
        write_package(path, **config)
    assert previous == path.read_bytes()
    assert not list(path.parent.glob(".transfer-*.tmp"))


@pytest.mark.parametrize(
    "limit,value",
    [
        ("MAX_SECONDS", -1),
        ("MAX_ARCHIVE_BYTES", 128),
        ("MAX_LINE_BYTES", 42),
        ("MAX_MANIFEST", 8),
        ("MAX_DATA_BYTES", 16),
    ],
)
def test_verification_budgets(bundle, monkeypatch, limit, value):
    path, trust, _, _ = bundle
    monkeypatch.setattr(archive, limit, value)
    with pytest.raises(ContractError):
        verify_package(path, trust)


def test_schema_artifacts_and_field_limits(bundle):
    _, _, config, _ = bundle
    for kind in (Manifest, Source, Article):
        path = ROOT / "packages/transfer_contract/schemas" / (kind.__name__.lower() + ".v1.json")
        data = json.loads(path.read_text(encoding="utf-8"))
        assert data.pop("$schema").endswith("2020-12/schema")
        assert data == kind.model_json_schema()
    article = config["articles"][0].model_dump()
    with pytest.raises(ValidationError):
        Article(**{**article, "text_sha256": "0" * 64})
    with pytest.raises(ValidationError):
        Article(**{**article, "author": "x" * 513})


def test_keygen_never_overwrites_or_colocates(bundle):
    _, trust, config, _ = bundle
    key = config["private_key"]
    prior = key.read_bytes()
    with pytest.raises(FileExistsError):
        generate_keys(key.parent, trust, "demo-v1")
    assert key.read_bytes() == prior
    with pytest.raises(ValueError):
        generate_keys(key.parent, key.parent / "public", "alt")
    with pytest.raises(ValueError):
        generate_keys(ROOT / "fixtures", trust, "alt")


def test_local_header_must_match_directory(bundle):
    path, trust, _, _ = bundle
    with path.open("r+b") as stream:
        stream.seek(8)  # Local compression method. Signed data and central directory are intact.
        stream.write(b"\x08\x00")
    with pytest.raises(ContractError, match="invalid_local_header"):
        verify_package(path, trust)
