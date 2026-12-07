import os
import re
import time
from pathlib import Path
from typing import Protocol
from urllib.parse import urlsplit

import httpx

from .ontology import Extraction

MODEL = "qwen2.5:14b-instruct-q4_K_M"
PROMPT_VERSION = "extract-v2"
PROMPT = Path(__file__).with_name("prompts").joinpath(f"{PROMPT_VERSION}.txt").read_text(encoding="utf-8")
SETTINGS = {"num_ctx": 8192, "num_predict": 2500, "temperature": 0, "seed": 7}


def generation_schema():
    schema = Extraction.model_json_schema()
    # Ollama's grammar compiler cannot represent these constraints. Pydantic
    # still validates the original patterns on every generated response.
    for model, field in (("Entity", "identifier"), ("Statement", "amount")):
        variants = schema["$defs"][model]["properties"][field]["anyOf"]
        for variant in variants:
            variant.pop("pattern", None)
    return schema


class ModelUnavailable(RuntimeError):
    code = "model_unavailable"


class InvalidExtraction(ValueError):
    code = "invalid_extraction"


class ExtractionProvider(Protocol):
    def metadata(self) -> dict: ...
    def extract(self, text: str) -> Extraction: ...


class Ollama:
    def __init__(self):
        url = os.getenv("OLLAMA_URL", "http://ollama:11434")
        parts = urlsplit(url)
        if (
            parts.scheme != "http"
            or parts.hostname
            not in {
                "ollama",
                "ollama.athena",
                "ollama.athena.svc",
                "ollama.athena.svc.cluster.local",
            }
            or parts.port != 11434
            or parts.username
            or parts.password
            or parts.path not in ("", "/")
            or parts.query
            or parts.fragment
        ):
            raise ValueError("internal Ollama Service required")
        self.client = httpx.Client(
            base_url=url, timeout=httpx.Timeout(120, connect=3), trust_env=False
        )
        self.model = os.getenv("OLLAMA_MODEL", MODEL)

    def metadata(self):
        try:
            records = self.client.get("/api/tags").raise_for_status().json()["models"]
            model = next(m for m in records if m["name"] == self.model)
            version = self.client.get("/api/version").raise_for_status().json()["version"]
            expected = os.getenv("OLLAMA_MODEL_DIGEST")
            if expected and model["digest"].removeprefix("sha256:") != expected.removeprefix(
                "sha256:"
            ):
                raise ModelUnavailable()
            return dict(
                model=self.model,
                digest=model["digest"],
                quantization=model["details"]["quantization_level"],
                runtime="ollama/" + version,
                prompt_version=PROMPT_VERSION,
                schema_version="1",
                settings=SETTINGS,
            )
        except (httpx.HTTPError, StopIteration, KeyError) as exc:
            raise ModelUnavailable() from exc

    def extract(self, text):
        try:
            data = (
                self.client.post(
                    "/api/chat",
                    json={
                        "model": self.model,
                        "stream": False,
                        "format": generation_schema(),
                        "options": SETTINGS,
                        "messages": [
                            {"role": "system", "content": PROMPT},
                            {"role": "user", "content": text},
                        ],
                    },
                )
                .raise_for_status()
                .json()
            )
        except httpx.HTTPError as exc:
            raise ModelUnavailable() from exc
        try:
            if data.get("done_reason") == "length":
                raise InvalidExtraction()
            return Extraction.model_validate_json(data["message"]["content"])
        except (KeyError, ValueError) as exc:
            raise InvalidExtraction() from exc


def chunks(text, size=1800, overlap=250):
    start = 0
    while start < len(text):
        end = min(start + size, len(text))
        yield start, text[start:end]
        if end == len(text):
            break
        start = end - overlap


def anchor(fragment, text, offset):
    pos = text.find(fragment)
    if pos < 0 or text.find(fragment, pos + 1) >= 0:
        raise InvalidExtraction("ambiguous or missing quotation")
    return offset + pos, offset + pos + len(fragment)


ORGANIZATIONS = {"ORGANIZATION", "INSTITUTION"}
PARTIES = ORGANIZATIONS | {"PERSON"}
ENDPOINT_TYPES = {
    "HAS_ROLE_IN": ({"PERSON"}, ORGANIZATIONS),
    "HEADQUARTERED_IN": (ORGANIZATIONS, {"PLACE"}),
    "SIGNED_CONTRACT": (PARTIES, {"CONTRACT"}),
    "CONTRACT_AUTHORITY": ({"CONTRACT"}, ORGANIZATIONS),
    "CONTRACT_BENEFICIARY": ({"CONTRACT"}, PARTIES),
    "PROJECT_LOCATION": ({"PROJECT"}, {"PLACE"}),
    "CONTRACT_AMOUNT": ({"CONTRACT"}, set()),
}


def grounded(provider, text, on_entity=None):
    seen = set()
    deadline = time.monotonic() + 1200
    for start, part in chunks(text):
        if time.monotonic() > deadline:
            raise TimeoutError("analysis_deadline")
        output = provider.extract(part)
        entities = {}
        for entity in output.entities:
            if entity.local_id in entities:
                raise InvalidExtraction()
            span = anchor(entity.mention, part, start)
            if entity.identifier:
                tail = part[span[1] - start : span[1] - start + 170]
                adjacent = re.match(
                    r"^\s*[\[(,:]\s*" + re.escape(entity.identifier) + r"(?=[\s\]),.;]|$)", tail
                )
                if entity.identifier not in entity.mention and not adjacent:
                    raise InvalidExtraction("ungrounded identifier")
            entities[entity.local_id] = (entity, span)
            if on_entity is not None:
                on_entity(entity, span)
        for claim in output.claims:
            span = anchor(claim.quote, part, start)
            quote = claim.quote.casefold()
            if re.search(r"\b(nu|niciodată|nici|not|never)\b", quote) and claim.negated is False:
                raise InvalidExtraction("polarity requires review")
            if (
                re.search(r"\b(va|vor|urmează să|intenționează să|will)\b", quote)
                and claim.modality == "realized"
            ):
                raise InvalidExtraction("modality requires review")
            if claim.subject not in entities or (claim.object and claim.object not in entities):
                raise InvalidExtraction()
            subj = entities[claim.subject]
            obj = entities.get(claim.object)
            allowed_subject, allowed_object = ENDPOINT_TYPES[claim.predicate]
            if subj[0].type not in allowed_subject or (obj and obj[0].type not in allowed_object):
                raise InvalidExtraction("incompatible entity types")
            # Ignore provider-local IDs when removing overlapping quotations.
            signature = (
                span,
                subj[1],
                obj[1] if obj else None,
                claim.model_dump_json(exclude={"subject", "object"}),
            )
            if signature not in seen:
                seen.add(signature)
                yield claim, span, subj, obj
