from typing import Annotated, Any, Literal

from pydantic import ConfigDict, Field

from ahanroba_api.schemas.common import Schema, StoredText

Task = Literal["summarize", "classify", "suggest", "explain", "draft"]
Tone = Literal["neutral", "good", "warn", "risk"]
Source = Literal["model", "rules"]
StopReason = Literal["unavailable", "rate_limited", "provider_rejected", "other"]
SURFACE = r"^[a-z0-9_.-]+$"
IGNORED = (
    "Accepted so that every Resana product takes the same body; the answer is always for Ahanroba"
)


class AssistLabelIn(Schema):
    model_config = ConfigDict(extra="forbid")

    value: StoredText = Field(min_length=1, max_length=40)
    description: StoredText = Field(default="", max_length=200)


Labels = Annotated[
    list[AssistLabelIn],
    Field(
        min_length=2,
        max_length=12,
        description="Use distinct label values, even when descriptions differ.",
        json_schema_extra={"uniqueItems": True},
    ),
]


class AssistIn(Schema):
    product: str | None = Field(default=None, max_length=40, description=IGNORED)
    surface: str = Field(min_length=1, max_length=64, pattern=SURFACE)
    task: Task
    locale: Literal["en", "fa"] = "en"
    title: str | None = Field(default=None, max_length=200)
    context: dict[str, Any]
    labels: Labels | None = None
    instruction: str | None = Field(default=None, max_length=500)
    refresh: bool = False


class AssistPointOut(Schema):
    text: str
    tone: Tone


class AssistLabelOut(Schema):
    value: str
    confidence: float
    rationale: str


class AssistActionOut(Schema):
    label: str
    prompt: str


class AssistOut(Schema):
    task: Task
    headline: str
    points: list[AssistPointOut]
    label: AssistLabelOut | None
    actions: list[AssistActionOut]
    draft: str | None
    source: Source
    stop_reason: StopReason | None = None
    model: str | None
    cached: bool
    generated_at: str


class SortItemIn(Schema):
    model_config = ConfigDict(extra="forbid")

    id: StoredText = Field(min_length=1, max_length=64)
    text: StoredText = Field(min_length=1, max_length=2000)


class SortIn(Schema):
    model_config = ConfigDict(extra="forbid")

    product: StoredText | None = Field(default=None, max_length=40, description=IGNORED)
    surface: str = Field(min_length=1, max_length=64, pattern=SURFACE)
    locale: Literal["en", "fa"] = "en"
    labels: Labels
    items: list[SortItemIn] = Field(
        min_length=1,
        max_length=25,
        description="Use distinct item IDs so each decision maps to one input.",
        json_schema_extra={"uniqueItems": True},
    )
    instruction: StoredText | None = Field(default=None, max_length=500)
    refresh: bool = False


class SortedItemOut(Schema):
    id: str
    label: str | None
    confidence: float
    rationale: str


class SortOut(Schema):
    items: list[SortedItemOut]
    source: Source
    stop_reason: StopReason | None = None
    model: str | None
    cached: bool
