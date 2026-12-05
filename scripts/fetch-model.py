"""Online preparation on the acquisition station. Copies only the pinned Qwen manifest and blobs."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import tempfile
from urllib.request import urlopen

DIGEST = "845dbda0ea48ed749caafd9e6037047aa19acfcfd82e704d7ca97d631a0b697e"
BASE = "https://registry.ollama.ai/v2/library/qwen2.5/"
TAG = "7b-instruct-q4_K_M"


def download(destination):
    with urlopen(BASE + "manifests/" + TAG, timeout=60) as response:
        manifest = response.read(1024 * 1024)
    if hashlib.sha256(manifest).hexdigest() != DIGEST:
        raise ValueError("model manifest differs from pinned release")
    parsed = json.loads(manifest)
    blobs = destination / "blobs"
    blobs.mkdir(parents=True, exist_ok=True)
    for record in [parsed["config"], *parsed["layers"]]:
        digest = record["digest"]
        dest = blobs / digest.replace(":", "-")
        with tempfile.NamedTemporaryFile(dir=blobs, delete=False) as handle:
            temp = Path(handle.name)
        checksum = hashlib.sha256()
        try:
            with temp.open("wb") as handle:
                with urlopen(BASE + "blobs/" + digest, timeout=180) as response:
                    while chunk := response.read(1024 * 1024):
                        if handle.tell() + len(chunk) > record["size"]:
                            raise ValueError("model blob exceeds expected size")
                        handle.write(chunk)
                        checksum.update(chunk)
            if checksum.hexdigest() != digest[7:] or temp.stat().st_size != record["size"]:
                raise ValueError("invalid model blob")
            os.replace(temp, dest)
        finally:
            temp.unlink(missing_ok=True)
    target = destination / "manifests/registry.ollama.ai/library/qwen2.5" / TAG
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(manifest)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("destination", type=Path)
    download(parser.parse_args().destination)
