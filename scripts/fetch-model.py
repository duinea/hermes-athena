"""Online preparation on the acquisition station. Copies the pinned model manifest and verified blobs for the selected application."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import tempfile
from urllib.request import urlopen

DIGEST = "7cdf5a0187d5c58cc5d369b255592f7841d1c4696d45a8c8a9489440385b22f6"
TAG = "14b-instruct-q4_K_M"


def download(destination, app="athena"):
    family, tag, digest = (
        ("library/gemma3", "4b-it-q4_K_M", "68ceab7e468a31c988b44d5a4984a0e21f58c4f7158c6ce29c1804babac38df7")
        if app == "hermes" else ("library/qwen2.5", TAG, DIGEST)
    )
    base = f"https://registry.ollama.ai/v2/{family}/"
    with urlopen(base + "manifests/" + tag, timeout=60) as response:
        manifest = response.read(1024 * 1024)
    if hashlib.sha256(manifest).hexdigest() != digest:
        raise ValueError("model manifest differs from pinned release")
    parsed = json.loads(manifest)
    blobs = destination / "blobs"
    blobs.mkdir(parents=True, exist_ok=True)
    for record in [parsed["config"], *parsed["layers"]]:
        digest = record["digest"]
        dest = blobs / digest.replace(":", "-")
        if dest.is_file() and dest.stat().st_size == record["size"]:
            with dest.open("rb") as cached:
                if hashlib.file_digest(cached, "sha256").hexdigest() == digest[7:]:
                    continue
        with tempfile.NamedTemporaryFile(dir=blobs, delete=False) as handle:
            temp = Path(handle.name)
        checksum = hashlib.sha256()
        try:
            with temp.open("wb") as handle:
                with urlopen(base + "blobs/" + digest, timeout=180) as response:
                    while chunk := response.read(1024 * 1024):
                        if handle.tell() + len(chunk) > record["size"]:
                            raise ValueError("model blob exceeds expected size")
                        handle.write(chunk)
                        checksum.update(chunk)
            if checksum.hexdigest() != digest[7:] or temp.stat().st_size != record["size"]:
                raise ValueError("invalid model blob")
            temp.chmod(0o644)
            os.replace(temp, dest)
        finally:
            temp.unlink(missing_ok=True)
    target = destination / "manifests/registry.ollama.ai" / family / tag
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as handle:
        handle.write(manifest)
        staged = Path(handle.name)
    staged.chmod(0o644)
    os.replace(staged, target)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("destination", type=Path)
    parser.add_argument("--app", choices=("athena", "hermes"), default="athena")
    args = parser.parse_args()
    download(args.destination, args.app)
