from datetime import date
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Name = Annotated[str, Field(min_length=1, max_length=200)]
Identifier = Annotated[str, Field(pattern=r"^[a-zA-Z][a-zA-Z0-9._-]{0,30}:[^\s]{1,120}$")]
Type = Literal["PERSON", "ORGANIZATION", "INSTITUTION", "PLACE", "CONTRACT", "PROJECT"]
Predicate = Literal[
    "HAS_ROLE_IN",
    "HEADQUARTERED_IN",
    "SIGNED_CONTRACT",
    "CONTRACT_AUTHORITY",
    "CONTRACT_BENEFICIARY",
    "PROJECT_LOCATION",
    "CONTRACT_AMOUNT",
]
Modality = Literal["realized", "planned", "conditional", "unknown"]


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=False)


class Entity(Model):
    local_id: Name
    label: Name
    type: Type
    identifier: Identifier | None = None
    mention: Name
    aliases: list[Name] = Field(default_factory=list, max_length=10)


class Statement(Model):
    subject: Name
    predicate: Predicate
    object: Name | None = None
    amount: Annotated[Decimal, Field(max_digits=30, decimal_places=8)] | None = None
    currency: Annotated[str, Field(pattern="^[A-Z]{3}$")] | None = None
    vat: Literal["included", "excluded"] | None = None
    role: Name | None = None
    modality: Modality = "unknown"
    negated: bool | None = None
    attribution: Name | None = None
    event_date: date | None = None
    event_end: date | None = None
    context: Name | None = None
    quote: Annotated[str, Field(min_length=1, max_length=2000)]

    @model_validator(mode="after")
    def object_kind(self):
        if self.event_end and (not self.event_date or self.event_end < self.event_date):
            raise ValueError("invalid event interval")
        if self.predicate == "CONTRACT_AMOUNT":
            if self.amount is None or self.object is not None:
                raise ValueError("amount required")
        elif not self.object or self.amount is not None:
            raise ValueError("entity required")
        return self


class Extraction(Model):
    entities: list[Entity] = Field(max_length=60)
    claims: list[Statement] = Field(max_length=60)


class Reference(Model):
    dataset: Annotated[str, Field(pattern=r"^(real|demo:[A-Za-z0-9_-]{1,60})$")]
    record_key: Name
    snapshot: int = Field(ge=1, le=999999999)
    subject_key: Identifier
    subject_type: Type
    subject_name: Name
    aliases: list[Name] = Field(default_factory=list, max_length=20)
    predicate: Predicate
    object_key: Identifier | None = None
    amount: Annotated[Decimal, Field(max_digits=30, decimal_places=8)] | None = None
    currency: Annotated[str, Field(pattern="^[A-Z]{3}$")] | None = None
    vat: Literal["included", "excluded"] | None = None
    role: Name | None = None
    modality: Modality
    negated: bool
    attribution: Name | None = None
    context: Name | None = None
    valid_from: date
    valid_to: date
    origin: Name
    justification: Annotated[str, Field(min_length=3, max_length=800)]
    source_class: Literal["synthetic", "official", "reviewed_osint"]
    origin_hashes: list[Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]] = Field(max_length=50)
    independent: bool

    @model_validator(mode="after")
    def bounds(self):
        if self.valid_to < self.valid_from or (
            (self.dataset == "real") == (self.source_class == "synthetic")
        ):
            raise ValueError("dataset or time conflict")
        if self.source_class == "reviewed_osint" and not self.origin_hashes:
            raise ValueError("origin hashes required")
        if self.predicate == "CONTRACT_AMOUNT" and self.amount is None:
            raise ValueError("amount required")
        if self.predicate != "CONTRACT_AMOUNT" and not self.object_key:
            raise ValueError("object_key required")
        return self
