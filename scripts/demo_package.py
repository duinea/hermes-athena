"""Sign the synthetic roles scenario for offline acceptance on a disposable Athena release."""

import argparse
import hashlib
import json
from pathlib import Path

from packages.transfer_contract import Article, Source, write_package


def build(path, private_key, key_id):
    fixture = Path(__file__).resolve().parents[1] / "fixtures/evaluation/role-article.json"
    data = json.loads(fixture.read_text(encoding="utf-8"))
    item = data.pop("article")
    article = Article(**item, text_sha256=hashlib.sha256(item["text"].encode()).hexdigest())
    source = Source(**data.pop("source"))
    return write_package(
        path, articles=[article], sources=[source], private_key=private_key, key_id=key_id, **data
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("--private-key", type=Path, required=True)
    parser.add_argument("--key-id", required=True)
    options = parser.parse_args()
    if options.output.exists():
        parser.error("Choose a new output file")
    print(build(options.output, options.private_key, options.key_id).model_dump_json(indent=2))
