import re
from datetime import date, datetime
from typing import Annotated, Any, ClassVar, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

# Mirror TextGuard in the public schema. Python's regex engine accepts the
# surrogate range. JSON parsers combine valid pairs into a single character.
StoredText = Annotated[str, Field(pattern=re.compile(r"^[^\u0000\uD800-\uDFFF]*$"))]


class Schema(BaseModel):
    model_config = ConfigDict(json_schema_serialization_defaults_required=True)


_NULL = {"type": "null"}


def _drop_null(schema: dict[str, Any], model: type[Any]) -> None:
    clearable: frozenset[str] = getattr(model, "clearable", frozenset())
    for name, prop in schema.get("properties", {}).items():
        options = prop.get("anyOf")
        if name in clearable or not options or _NULL not in options:
            continue
        rest = [option for option in options if option != _NULL]
        del prop["anyOf"]
        prop.pop("default", None)
        if len(rest) == 1:
            prop.update(rest[0])
        else:
            prop["anyOf"] = rest


class PatchSchema(Schema):
    model_config = ConfigDict(json_schema_extra=_drop_null)
    clearable: ClassVar[frozenset[str]] = frozenset()

    @model_validator(mode="after")
    def _only_clearable_nulls(self) -> Self:
        for name in sorted(self.model_fields_set - self.clearable):
            if getattr(self, name) is None:
                raise ValueError(f"{name} cannot be null")
        return self


class ORM(Schema):
    model_config = ConfigDict(from_attributes=True)


class ProblemOut(Schema):
    model_config = ConfigDict(extra="allow")

    type: str
    title: str
    status: int
    detail: str | None = None
    instance: str | None = None
    code: str
    trace_id: str | None = None


class Money(Schema):
    amount: int
    currency: Literal["IRR"] = "IRR"


class Ok(Schema):
    ok: bool = True


class ContactabilityItem(Schema):
    channel: str
    state: str
    reason: str
    computed_at: datetime | None = None


class Reason(Schema):
    text: str
    ref: str | None = None


class TagOut(ORM):
    id: str
    name: str
    color: str


class TagCreate(Schema):
    name: str = Field(min_length=1, max_length=80)
    color: Literal["sky", "copper", "violet", "red", "green", "ink"] = "sky"


class TalentSummary(Schema):
    id: str
    display_name: str | None
    name_fa: str | None = None
    name_en: str | None = None
    headline: str | None = None
    city: str | None = None
    city_label: str | None = None
    remote_ok: bool | None = None
    experience_years: int | None = None
    skills: list[str] = Field(default_factory=list)
    status: str
    resume_date: date | None = None
    resume_age: str | None = None
    freshness_warning: str | None = None
    last_interaction_at: datetime | None = None
    contactability: dict[str, str] = Field(default_factory=dict)
    contactability_reasons: dict[str, str] = Field(default_factory=dict)
    sources: list[str] = Field(default_factory=list)
    primary_basis: str
    tags: list[TagOut] = Field(default_factory=list)
    owner_id: str | None = None
    created_at: datetime


class SampleRow(Schema):
    values: list[Any]


Locale = Literal["en", "fa"]
