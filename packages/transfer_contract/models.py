"""TransferPackage v1 wire models. All text is preserved as decoded."""

import hashlib
import re
from datetime import datetime, timedelta
from typing import Annotated, Literal
from urllib.parse import urlsplit
from uuid import UUID

from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)

MAX_ARCHIVE_BYTES = 32 * 1024**2
MAX_DATA_BYTES = 30 * 1024**2
MAX_LINE_BYTES = 2 * 1024**2
MAX_TEXT_CHARS = 262144
MAX_SOURCES = 2000
MAX_ARTICLES = 10000
KEY_PATTERN = r"^[a-zA-Z0-9][a-zA-Z0-9_-]{0,62}$"


def require_utc(value: datetime) -> datetime:
    if value.utcoffset() != timedelta(0):
        raise ValueError("UTC timestamp required")
    return value


def check_timestamp_format(value):
    if isinstance(value, datetime):
        return value
    pattern = r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?(?:Z|\+00:00)"
    if not isinstance(value, str) or not re.fullmatch(pattern, value):
        raise ValueError("UTC timestamp with an explicit date and time required")
    return datetime.fromisoformat(value)


def valid_key_id(value):
    reserved = {"CON", "PRN", "AUX", "NUL"} | {
        f"{prefix}{n}" for prefix in ("COM", "LPT") for n in range(10)
    }
    return (
        isinstance(value, str)
        and re.fullmatch(KEY_PATTERN, value)
        and value.upper() not in reserved
    )


def require_http(value: str) -> str:
    parts = urlsplit(value)
    if (
        parts.scheme not in ("https", "http")
        or not parts.hostname
        or parts.username is not None
        or parts.password is not None
        or any(ord(char) < 33 or char == "\\" for char in value)
    ):
        raise ValueError("invalid article URL")
    return value


Stamp = Annotated[datetime, BeforeValidator(check_timestamp_format), AfterValidator(require_utc)]
Url = Annotated[
    str, Field(min_length=1, max_length=2048, pattern=r"^https?://"), AfterValidator(require_http)
]
Digest = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$", min_length=64, max_length=64)]
Domain = Annotated[
    str, Field(min_length=1, max_length=253, pattern=r"^[a-z0-9]([a-z0-9.-]*[a-z0-9])?$")
]


class Record(BaseModel):
    model_config = ConfigDict(
        extra="forbid", frozen=True, hide_input_in_errors=True, allow_inf_nan=False
    )


class Source(Record):
    source_id: UUID
    name: str = Field(min_length=1, max_length=200)
    domains: list[Domain] = Field(min_length=1, max_length=24)
    source_type: str = Field(min_length=1, max_length=40)
    rss_url: Url | None = None


class Article(Record):
    revision_id: UUID
    article_id: UUID
    source_id: UUID
    original_url: Url
    canonical_url: Url
    title: str = Field(min_length=1, max_length=2048)
    author: str | None = Field(default=None, max_length=512)
    language: str | None = Field(default=None, max_length=64)
    text: str = Field(min_length=1, max_length=MAX_TEXT_CHARS)
    text_sha256: Digest
    published_at: Stamp | None = None
    modified_at: Stamp | None = None
    collected_at: Stamp
    parser_version: str = Field(min_length=1, max_length=128)

    @model_validator(mode="after")
    def verify_text(self):
        if hashlib.sha256(self.text.encode("utf-8")).hexdigest() != self.text_sha256:
            raise ValueError("text digest mismatch")
        return self


class FileEntry(Record):
    path: Literal["sources.jsonl", "articles.jsonl"]
    size: int = Field(strict=True, ge=0, le=MAX_DATA_BYTES)
    sha256: Digest


class Counts(Record):
    sources: int = Field(strict=True, ge=1, le=MAX_SOURCES)
    articles: int = Field(strict=True, ge=1, le=MAX_ARTICLES)


class Manifest(Record):
    schema_version: Literal[1]
    package_id: UUID
    producer_id: UUID
    created_at: Stamp
    key_id: str = Field(pattern=KEY_PATTERN, max_length=63)
    dataset: str = Field(pattern=r"^(real|demo:[a-z0-9][a-z0-9_-]{0,47})$", max_length=53)
    counts: Counts
    files: list[FileEntry] = Field(min_length=2, max_length=2)

    @field_validator("schema_version", mode="before")
    @classmethod
    def integer_version(cls, value):
        if type(value) is not int:
            raise ValueError("integer schema version required")
        return value

    @model_validator(mode="after")
    def verify_files(self):
        if {entry.path for entry in self.files} != {"articles.jsonl", "sources.jsonl"}:
            raise ValueError("invalid data file list")
        if sum(entry.size for entry in self.files) > MAX_DATA_BYTES:
            raise ValueError("data byte limit exceeded")
        return self
