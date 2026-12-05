"""Verify the offline Ollama model before publishing its manifest to the model store."""
import hashlib
import json
import os
from pathlib import Path
import tempfile

TAG = "7b-instruct-q4_K_M"
DIGEST = "845dbda0ea48ed749caafd9e6037047aa19acfcfd82e704d7ca97d631a0b697e"
MODEL_PATH = Path("manifests/registry.ollama.ai/library/qwen2.5") / TAG

def load(source=Path("/bundle"), destination=Path("/models")):
    with (source / MODEL_PATH).open("rb") as handle:
        manifest = handle.read(1024 * 1024)
        if handle.read(1):
            raise ValueError("model manifest exceeds size limit")
    if hashlib.sha256(manifest).hexdigest() != DIGEST:
        raise ValueError("model manifest digest mismatch")
    parsed = json.loads(manifest)
    (destination / "blobs").mkdir(parents=True, exist_ok=True)
    for blob in [parsed["config"], *parsed["layers"]]:
        name = blob["digest"].replace(":", "-")
        target = destination / "blobs" / name
        digest = hashlib.sha256()
        with (source / "blobs" / name).open("rb") as src:
            if os.fstat(src.fileno()).st_size != blob["size"]:
                raise ValueError("model blob size mismatch")
            with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as out:
                temp = Path(out.name)
            try:
                with temp.open("wb") as out:
                    while chunk := src.read(1048576):
                        if out.tell() + len(chunk) > blob["size"]:
                            raise ValueError("model blob exceeds expected size")
                        digest.update(chunk)
                        out.write(chunk)
                if digest.hexdigest() != name[7:] or temp.stat().st_size != blob["size"]:
                    raise ValueError("model blob digest mismatch")
                os.replace(temp, target)
            finally:
                temp.unlink(missing_ok=True)
    final = destination / MODEL_PATH
    final.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=final.parent, delete=False) as tmp:
        tmp.write(manifest)
    os.replace(tmp.name, final)

if __name__ == "__main__":
    load()
