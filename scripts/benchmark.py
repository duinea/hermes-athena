"""Run inside Athena against the installed local model. Exact annotation comparison."""

import argparse
import json
import time
import tracemalloc
from collections import Counter
from pathlib import Path

from apps.athena.backend.provider import (
    InvalidExtraction,
    ModelUnavailable,
    Ollama,
    grounded,
)


def records(path):
    examples = [
        json.loads(line)
        for line in Path(path).read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    groups = {}
    texts = {}
    periods = {"development": [], "evaluation": []}
    for ex in examples:
        part = ex["partition"]
        if (
            groups.setdefault(ex["duplicate_group"], part) != part
            or texts.setdefault(ex["text"], part) != part
        ):
            raise ValueError("duplicate crosses partition")
        periods[part].append(ex["event_time"])
        if ex["dataset"] == "real" and (
            ex["annotation_status"] != "independently_reviewed" or not ex["annotator"]
        ):
            raise ValueError("independently reviewed annotations required")
    if all(periods.values()) and max(periods["development"]) >= min(periods["evaluation"]):
        raise ValueError("temporal overlap")
    return examples


def signature(data):
    keys = (
        "subject",
        "predicate",
        "object",
        "amount",
        "currency",
        "vat",
        "role",
        "modality",
        "negated",
        "attribution",
        "event_date",
        "event_end",
        "context",
        "quote",
    )
    return tuple(data.get(k) for k in keys)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("annotations")
    parser.add_argument("--partition", choices=["development", "evaluation"], default="evaluation")
    args = parser.parse_args()
    provider = Ollama()
    print(json.dumps(provider.metadata(), ensure_ascii=False))
    for example in records(args.annotations):
        if example["partition"] != args.partition:
            continue
        gold = Counter(signature(c) for c in example["claims"])
        predicted = Counter()
        start = time.monotonic()
        tracemalloc.start()
        report = {
            "id": example["id"],
            "dataset": example["dataset"],
            "json_schema_valid": None,
            "evidence_valid": None,
        }
        try:
            for c, _, s, o in grounded(provider, example["text"]):
                obj = c.model_dump(mode="json")
                obj.update(subject=s[0].label, object=o[0].label if o else None)
                predicted[signature(obj)] += 1
            report.update(
                json_schema_valid=True,
                evidence_valid=True,
                correct=sum((predicted & gold).values()),
                incorrect=sum((predicted - gold).values()),
                missed=sum((gold - predicted).values()),
            )
        except InvalidExtraction as exc:
            schema_error = exc.__cause__ is not None
            report.update(
                error=exc.code,
                json_schema_valid=not schema_error,
                evidence_valid=False if not schema_error else None,
            )
        except ModelUnavailable as exc:
            report.update(error=exc.code)
        peak = tracemalloc.get_traced_memory()[1]
        tracemalloc.stop()
        report.update(
            latency_seconds=round(time.monotonic() - start, 3), python_allocated_peak_bytes=peak
        )
        memory = provider.client.get("/api/ps").raise_for_status().json()["models"]
        report["runtime_reported_vram_bytes"] = next(
            (m.get("size_vram") for m in memory if m["name"] == provider.model), None
        )
        print(json.dumps(report, ensure_ascii=False))
    provider.client.close()


if __name__ == "__main__":
    from packages.runtime.gpu_slot import job_slot

    with job_slot():
        main()
