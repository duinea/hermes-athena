import argparse
import json
from pathlib import Path

from .archive import verify_package
from .keys import generate_keys
from .models import Article, Manifest, Source


def main():
    parser = argparse.ArgumentParser(description="TransferPackage v1")
    commands = parser.add_subparsers(dest="action", required=True)
    keys = commands.add_parser("keygen")
    for option in ("private-dir", "trust-dir", "key-id"):
        keys.add_argument("--" + option, required=True)
    verify = commands.add_parser("verify")
    verify.add_argument("archive")
    verify.add_argument("--trust-dir", required=True)
    schemas = commands.add_parser("schemas")
    schemas.add_argument("--output", type=Path, default=Path(__file__).parent / "schemas")
    args = parser.parse_args()
    if args.action == "keygen":
        for path in generate_keys(args.private_dir, args.trust_dir, args.key_id):
            print(path)
    elif args.action == "verify":
        print(verify_package(args.archive, args.trust_dir).model_dump_json(indent=2))
    else:
        args.output.mkdir(parents=True, exist_ok=True)
        for kind in (Manifest, Source, Article):
            schema = {
                "$schema": "https://json-schema.org/draft/2020-12/schema",
                **kind.model_json_schema(),
            }
            (args.output / (kind.__name__.lower() + ".v1.json")).write_text(
                json.dumps(schema, indent=2) + "\n", encoding="utf-8"
            )


if __name__ == "__main__":
    main()
