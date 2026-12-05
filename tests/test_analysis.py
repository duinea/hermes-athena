from datetime import date
from pathlib import Path
from unittest.mock import Mock

import pytest

from apps.athena.backend.analysis import entity_id
from apps.athena.backend.ontology import Entity, Extraction, Reference, Statement
from apps.athena.backend.provider import (
    InvalidExtraction,
    ModelUnavailable,
    Ollama,
    anchor,
    chunks,
    grounded,
)
from apps.athena.backend.scoring import assess, summarize
from scripts.benchmark import records

ROOT = Path(__file__).resolve().parents[1]
REFERENCE = Reference.model_validate_json(
    (ROOT / "fixtures/evaluation/reference.json").read_text(encoding="utf-8")
)
CLAIM = Statement(
    subject="p",
    predicate="HAS_ROLE_IN",
    object="org",
    role="director",
    modality="realized",
    negated=False,
    event_date=date(2024, 2, 1),
    quote="Ana este director la institut.",
)


def result(refs, claim=CLAIM, **changes):
    defaults = dict(
        subject_key=REFERENCE.subject_key,
        object_key=REFERENCE.object_key,
        dataset=REFERENCE.dataset,
        origin_hash="e" * 64,
        accepted=True,
    )
    return assess(claim, references=refs, **{**defaults, **changes})


def test_denominators_and_duplicate_evidence():
    checks = ["a", "b", "c", "d"]
    obs = {"a": {"r": True, "r2": True}, "b": {"r": True}, "c": {"r": False}}
    out = summarize(checks, obs)
    assert (
        out["M"],
        out["C"],
        out["A"],
        out["evidence_support_score"],
        out["verification_coverage"],
    ) == (2, 3, 4, 50, 75)
    assert out["status"] == "CONFLICTING"
    assert out["truth_probability"] is None


def test_comparability_and_conflicts():
    ref = [("one", REFERENCE)]
    assert result(ref)["status"] == "SUPPORTED"
    oppose = ("two", REFERENCE.model_copy(update={"negated": True}))
    assert result([oppose])["status"] == "REFUTED"
    assert result(ref + [oppose])["status"] == "CONFLICTING"
    assert result(ref, accepted=False)["evidence_support_score"] is None
    assert result(ref, subject_key="DEMO:another")["status"] == "INDETERMINATE"
    assert (
        result(ref, claim=CLAIM.model_copy(update={"event_date": date(2026, 1, 1)}))["status"]
        == "INDETERMINATE"
    )


def test_independence_dataset_and_missing_records():
    copy = REFERENCE.model_copy(update={"origin_hashes": ["e" * 64]})
    for out in (result([]), result([("copy", copy)]), result([("s", REFERENCE)], dataset="real")):
        assert out["status"] == "INSUFFICIENT_EVIDENCE" and out["verification_coverage"] == 0
        assert out["evidence_support_score"] is None


@pytest.mark.parametrize("currency,vat", [("EUR", "included"), ("RON", "excluded"), ("RON", None)])
def test_money(currency, vat):
    from decimal import Decimal

    claim = Statement(
        subject="contract",
        predicate="CONTRACT_AMOUNT",
        amount="10.02",
        currency=currency,
        vat=vat,
        negated=False,
        modality="realized",
        event_date=date(2024, 1, 1),
        quote="10,02",
    )
    ref = REFERENCE.model_copy(
        update=dict(
            predicate="CONTRACT_AMOUNT", amount=Decimal("10.02"), currency="RON", vat="included"
        )
    )
    assert result([("r", ref)], claim=claim)["status"] == "INDETERMINATE"


def test_homonyms_and_unicode():
    ent = Entity(local_id="a", label="Ana", mention="Ana", type="PERSON")
    assert entity_id("real", "doc1", ent, (1, 4)) != entity_id("real", "doc2", ent, (1, 4))
    assert anchor("Ana", "😀Ana", 0) == (1, 4)
    text = "abc" * 2500
    pieces = dict(chunks(text))
    assert all(text[start : start + len(chunk)] == chunk for start, chunk in pieces.items())
    assert max(start + len(chunk) for start, chunk in pieces.items()) == len(text)


@pytest.mark.parametrize("quote", ["Alun va semna contractul.", "Alun nu a cumpărat contractul."])
def test_misclassified_plans_and_negation(quote):
    output = Extraction(
        entities=[
            Entity(local_id="s", label="Alun", type="ORGANIZATION", mention="Alun"),
            Entity(local_id="o", label="contractul", type="CONTRACT", mention="contractul"),
        ],
        claims=[
            Statement(
                subject="s",
                object="o",
                predicate="SIGNED_CONTRACT",
                modality="realized",
                negated=False,
                quote=quote,
            )
        ],
    )
    provider = Mock()
    provider.extract.return_value = output
    with pytest.raises(InvalidExtraction):
        list(grounded(provider, "😀 " + quote))


def test_fixture_partitions():
    assert len(records(ROOT / "fixtures/evaluation/annotations.jsonl")) == 2


def test_provider_never_pulls_model(monkeypatch):
    provider = Ollama()
    provider.client.close()
    provider.client = Mock()
    provider.client.get.return_value.raise_for_status.return_value.json.return_value = {
        "models": []
    }
    with pytest.raises(ModelUnavailable):
        provider.metadata()
    provider.client.post.assert_not_called()
    monkeypatch.setenv("OLLAMA_URL", "https://external.example")
    with pytest.raises(ValueError):
        Ollama()


def test_invalid_model_output():
    provider = Ollama()
    provider.client.close()
    provider.client = Mock()
    provider.client.post.return_value.raise_for_status.return_value.json.return_value = {
        "message": {"content": "broken json"}
    }
    with pytest.raises(InvalidExtraction):
        provider.extract("Test")
