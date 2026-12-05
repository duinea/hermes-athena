import os
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from .models import valid_key_id


def generate_keys(private_dir, trust_dir, key_id):
    """Provision development keys once. Existing files are never replaced."""
    if not valid_key_id(key_id):
        raise ValueError("invalid_key_id")
    private_dir = Path(private_dir).resolve()
    trust_dir = Path(trust_dir).resolve()
    repo = Path(__file__).resolve().parents[2]
    if private_dir.is_relative_to(repo):
        raise ValueError("private_key_requires_external_directory")
    if private_dir.is_relative_to(trust_dir) or trust_dir.is_relative_to(private_dir):
        raise ValueError("key_directories_must_be_separate")
    private_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    trust_dir.mkdir(parents=True, exist_ok=True)
    private = private_dir / (key_id + ".pem")
    public = trust_dir / (key_id + ".pem")
    key = Ed25519PrivateKey.generate()
    fd = os.open(private, os.O_CREAT | os.O_EXCL | os.O_WRONLY | getattr(os, "O_BINARY", 0), 0o600)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(
                key.private_bytes(
                    serialization.Encoding.PEM,
                    serialization.PrivateFormat.PKCS8,
                    serialization.NoEncryption(),
                )
            )
        with public.open("xb") as stream:
            stream.write(
                key.public_key().public_bytes(
                    serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
                )
            )
    except BaseException:
        private.unlink(missing_ok=True)
        raise
    return private, public
