from pathlib import Path
from unittest.mock import Mock

from apps.athena.backend.ontology import Extraction, Reference
from apps.athena.backend.provider import grounded
from apps.athena.backend.scoring import assess
from apps.athena.backend.semantics import verified_sentence
from packages.transfer_contract import verify_package
from packages.transfer_contract.keys import generate_keys
from scripts.demo_package import build


def test_unrelated_mentions_survive_without_an_edge():
    provider = Mock()
    provider.extract.return_value = Extraction.model_validate(
        {
            "entities": [
                {"local_id": "a", "label": "Ana", "mention": "Ana", "type": "PERSON"},
                {"local_id": "b", "label": "Mara", "mention": "Mara", "type": "PERSON"},
            ],
            "claims": [],
        }
    )
    found = []
    claims = list(
        grounded(provider, "Ana și Mara.", on_entity=lambda e, s: found.append((e.label, s)))
    )
    assert claims == []
    assert found == [("Ana", (0, 3)), ("Mara", (7, 11))]


def test_signed_demo_to_anchored_and_assessed_claim(tmp_path):
    private, _ = generate_keys(tmp_path / "private", tmp_path / "trust", "demo")
    target = tmp_path / "sample.zip"
    build(target, private, "demo")
    docs = []
    manifest = verify_package(target, tmp_path / "trust", on_article=docs.append)
    doc = docs[0]
    ref = Reference.model_validate_json(
        (Path(__file__).parents[1] / "fixtures/evaluation/reference.json").read_text(
            encoding="utf-8"
        )
    )
    simulated = Mock()
    simulated.extract.return_value = Extraction.model_validate(
        dict(
            entities=[
                dict(
                    local_id="p",
                    label="Ana Munte",
                    mention="Ana Munte",
                    identifier=ref.subject_key,
                    type="PERSON",
                ),
                dict(
                    local_id="i",
                    label="Institutul Alun",
                    mention="Institutul Alun",
                    identifier=ref.object_key,
                    type="INSTITUTION",
                ),
            ],
            claims=[
                dict(
                    subject="p",
                    predicate="HAS_ROLE_IN",
                    object="i",
                    role="director",
                    modality="realized",
                    negated=False,
                    event_date="2024-01-02",
                    quote=doc.text,
                )
            ],
        )
    )
    ((claim, span, sub, obj),) = grounded(simulated, doc.text)
    assert doc.text[slice(*span)] == doc.text

    def qualifies(c):
        return verified_sentence(c, sub[0].label, obj[0].label, ref.subject_key, ref.object_key)

    assert qualifies(claim)
    assert not qualifies(claim.model_copy(update={"quote": "Ministerul susține că " + doc.text}))
    assert not qualifies(claim.model_copy(update={"role": "CEO"}))
    assert not qualifies(claim.model_copy(update={"negated": True}))
    result = assess(
        claim,
        ref.subject_key,
        ref.object_key,
        manifest.dataset,
        doc.text_sha256,
        [("fixture-v1", ref)],
        qualifies(claim),
    )
    assert (result["status"], result["M"], result["C"], result["A"]) == ("SUPPORTED", 2, 2, 2)
