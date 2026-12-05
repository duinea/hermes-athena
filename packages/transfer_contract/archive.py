"""Bounded file-only transport. Verification callbacks may only write private staging."""

import hashlib
import json
import os
import stat
import struct
import tempfile
import time
import zipfile
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)
from jsonschema import Draft202012Validator
from jsonschema.exceptions import ValidationError as SchemaError

from .models import (
    MAX_ARCHIVE_BYTES,
    MAX_ARTICLES,
    MAX_DATA_BYTES,
    MAX_LINE_BYTES,
    MAX_SOURCES,
    Article,
    Counts,
    FileEntry,
    Manifest,
    Source,
    valid_key_id,
)

DATA_FILES = ("sources.jsonl", "articles.jsonl")
MEMBERS = {*DATA_FILES, "manifest.json", "signature.sig"}
MAX_MANIFEST = 16384
MAX_SECONDS = 120


class ContractError(ValueError):
    def __init__(self, code):
        self.code = code
        super().__init__(code)


def _check_time(deadline):
    if time.monotonic() > deadline:
        raise ContractError("verification_timeout")


def _unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ContractError("duplicate_json_key")
        result[key] = value
    return result


def _json(raw):
    try:
        value = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_pairs)
    except (ValueError, RecursionError) as exc:
        raise ContractError("invalid_json") from exc
    if not isinstance(value, dict):
        raise ContractError("invalid_record")
    return value


@lru_cache(maxsize=3)
def _wire_validator(kind):
    schema = Path(__file__).parent / "schemas" / (kind.__name__.lower() + ".v1.json")
    return Draft202012Validator(json.loads(schema.read_text(encoding="utf-8")))


def _record(kind, raw):
    try:
        _wire_validator(kind).validate(_json(raw))
        return kind.model_validate_json(raw, strict=True)
    except (ValueError, SchemaError) as exc:
        raise ContractError("invalid_" + kind.__name__.lower()) from exc


def _check_directory(stream):
    # Bound central-directory allocation before ZipFile builds its list of members.
    size = stream.seek(0, os.SEEK_END)
    if not 22 <= size <= MAX_ARCHIVE_BYTES:
        raise ContractError("archive_size")
    stream.seek(-22, os.SEEK_END)
    sig, disk, first_disk, count_here, count, length, offset, comment = struct.unpack(
        "<4s4H2LH", stream.read(22)
    )
    if (
        sig != b"PK\x05\x06"
        or disk
        or first_disk
        or comment
        or count != 4
        or count_here != 4
        or length > 4096
        or offset + length + 22 != size
    ):
        raise ContractError("invalid_zip_directory")
    return offset


def _check_members(archive, stream, central_offset):
    entries = archive.infolist()
    if len(entries) != 4 or {e.orig_filename for e in entries} != MEMBERS:
        raise ContractError("invalid_archive_members")
    for entry in entries:
        if (
            entry.compress_type != zipfile.ZIP_STORED
            or entry.compress_size != entry.file_size
            or entry.flag_bits & ~0x800
            or entry.extra
            or entry.comment
            or entry.is_dir()
            or stat.S_IFMT(entry.external_attr >> 16) not in (0, stat.S_IFREG)
        ):
            raise ContractError("invalid_member_type")
    if sum(archive.getinfo(name).file_size for name in DATA_FILES) > MAX_DATA_BYTES:
        raise ContractError("data_size")
    if (
        archive.getinfo("manifest.json").file_size > MAX_MANIFEST
        or archive.getinfo("signature.sig").file_size != 64
    ):
        raise ContractError("invalid_signature_metadata")
    # STORE with no extras or descriptors has contiguous local records. Check both ZIP views.
    offset = 0
    for entry in sorted(entries, key=lambda member: member.header_offset):
        if entry.header_offset != offset:
            raise ContractError("unexpected_zip_data")
        stream.seek(offset)
        header = stream.read(30)
        if len(header) != 30:
            raise ContractError("invalid_local_header")
        magic, version, flags, method, _, _, crc, packed, size, namesize, extra = struct.unpack(
            "<4s5H3I2H", header
        )
        name = entry.filename.encode("ascii")
        if (
            magic != b"PK\x03\x04"
            or version >= 45
            or flags != entry.flag_bits
            or method != 0
            or crc != entry.CRC
            or packed != entry.compress_size
            or size != entry.file_size
            or extra
            or namesize != len(name)
            or stream.read(namesize) != name
        ):
            raise ContractError("invalid_local_header")
        offset += 30 + namesize + size
    if offset != central_offset:
        raise ContractError("unexpected_zip_data")


def _verify(path, lookup_key, on_source=None, on_article=None):
    deadline = time.monotonic() + MAX_SECONDS
    try:
        with Path(path).open("rb") as stream:
            central_offset = _check_directory(stream)
            with zipfile.ZipFile(stream) as archive:
                _check_members(archive, stream, central_offset)
                raw = archive.read("manifest.json")
                key_id = _json(raw).get("key_id")
                if not valid_key_id(key_id):
                    raise ContractError("invalid_key_id")
                lookup_key(key_id).verify(archive.read("signature.sig"), raw)
                manifest = _record(Manifest, raw)
                entries = {item.path: item for item in manifest.files}
                source_ids = set()
                revision_ids = set()
                article_sources = {}
                total = 0
                for name in DATA_FILES:
                    entry = entries[name]
                    is_source = name == "sources.jsonl"
                    expected = manifest.counts.sources if is_source else manifest.counts.articles
                    if archive.getinfo(name).file_size != entry.size:
                        raise ContractError("member_size")
                    digest = hashlib.sha256()
                    count = size = 0
                    with archive.open(name) as member:
                        while True:
                            _check_time(deadline)
                            line = member.readline(MAX_LINE_BYTES + 1)
                            if not line:
                                break
                            total += len(line)
                            size += len(line)
                            count += 1
                            if (
                                len(line) > MAX_LINE_BYTES
                                or total > MAX_DATA_BYTES
                                or size > entry.size
                            ):
                                raise ContractError("payload_limit")
                            if count > expected or not line.endswith(b"\n"):
                                raise ContractError("invalid_jsonl_count_or_terminator")
                            digest.update(line)
                            if is_source:
                                source = _record(Source, line)
                                if source.source_id in source_ids:
                                    raise ContractError("duplicate_source")
                                source_ids.add(source.source_id)
                                if on_source:
                                    on_source(source)
                            else:
                                article = _record(Article, line)
                                if (
                                    article.revision_id in revision_ids
                                    or article.source_id not in source_ids
                                ):
                                    raise ContractError("invalid_revision_reference")
                                revision_ids.add(article.revision_id)
                                origin = (article.source_id, article.canonical_url)
                                if article_sources.setdefault(article.article_id, origin) != origin:
                                    raise ContractError("article_identity_conflict")
                                if on_article:
                                    on_article(article)
                    if (
                        size != entry.size
                        or count != expected
                        or digest.hexdigest() != entry.sha256
                    ):
                        raise ContractError("payload_mismatch")
                _check_time(deadline)
                return manifest
    except InvalidSignature as exc:
        raise ContractError("invalid_signature") from exc
    except (zipfile.BadZipFile, EOFError, NotImplementedError) as exc:
        raise ContractError("invalid_zip") from exc


def verify_package(path, trust_dir, *, on_source=None, on_article=None):
    """Validate a closed file against local public keys. Discard staging on any exception."""

    def lookup(key_id):
        path = Path(trust_dir) / (key_id + ".pem")
        try:
            key = serialization.load_pem_public_key(path.read_bytes())
        except FileNotFoundError as exc:
            raise ContractError("unknown_key") from exc
        if not isinstance(key, Ed25519PublicKey):
            raise ContractError("invalid_trust_key")
        return key

    return _verify(path, lookup, on_source, on_article)


def write_package(
    path,
    *,
    sources,
    articles,
    producer_id,
    package_id,
    key_id,
    dataset,
    private_key,
    created_at=None,
):
    key = serialization.load_pem_private_key(Path(private_key).read_bytes(), password=None)
    if not isinstance(key, Ed25519PrivateKey):
        raise ContractError("invalid_signing_key")
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    entries = []
    counts = {}
    total = 0
    deadline = time.monotonic() + MAX_SECONDS
    fd, pending = tempfile.mkstemp(dir=path.parent, prefix=".transfer-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w+b") as stream:
            with zipfile.ZipFile(
                stream, "w", compression=zipfile.ZIP_STORED, allowZip64=False
            ) as archive:
                for name, kind, records, limit in [
                    ("sources", Source, sources, MAX_SOURCES),
                    ("articles", Article, articles, MAX_ARTICLES),
                ]:
                    filename = name + ".jsonl"
                    digest = hashlib.sha256()
                    count = size = 0
                    with archive.open(filename, "w") as member:
                        for item in records:
                            _check_time(deadline)
                            line = (
                                kind.model_validate(item).model_dump_json().encode("utf-8") + b"\n"
                            )
                            count += 1
                            total += len(line)
                            size += len(line)
                            if (
                                count > limit
                                or total > MAX_DATA_BYTES
                                or len(line) > MAX_LINE_BYTES
                            ):
                                raise ContractError("payload_limit")
                            member.write(line)
                            digest.update(line)
                    entries.append(FileEntry(path=filename, size=size, sha256=digest.hexdigest()))
                    counts[name] = count
                manifest = Manifest(
                    schema_version=1,
                    producer_id=producer_id,
                    package_id=package_id,
                    key_id=key_id,
                    dataset=dataset,
                    files=entries,
                    counts=Counts(**counts),
                    created_at=created_at or datetime.now(timezone.utc),
                )
                raw = manifest.model_dump_json().encode("utf-8")
                archive.writestr("manifest.json", raw)
                archive.writestr("signature.sig", key.sign(raw))
            stream.flush()
            os.fsync(stream.fileno())
        verified = _verify(pending, lambda _: key.public_key())
        os.replace(pending, path)
        return verified
    finally:
        Path(pending).unlink(missing_ok=True)
