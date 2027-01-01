from datetime import date, datetime
from typing import Annotated, Any, Literal

from pydantic import ConfigDict, Field, RootModel, StrictBool, model_validator

from ahanroba_api.domain.enums import LawfulBasis, SourceType, TaskKind
from ahanroba_api.schemas.common import ORM, ContactabilityItem, PatchSchema, Schema, TalentSummary
from ahanroba_common.ids import Ref
from ahanroba_common.jsontypes import IsoDateTime, json_int


class ProvenanceOut(ORM):
    id: str
    source_type: str
    batch_id: str | None
    collected_at: datetime | None
    lawful_basis: str
    notice_given: bool
    evidence_ref: str | None
    description: str | None
    fields: list[str]
    superseded_by: str | None = None
    created_at: datetime


class ContactPointMasked(ORM):
    id: str
    type: str
    masked: str
    verified: bool
    bounced: bool


class PoolRef(Schema):
    id: str
    name: str


class KadrStatusOut(Schema):
    application_id: str
    status: str | None = Field(None, description="Null until Kadr has answered once")
    job_title: str | None = None
    changed_at: datetime | None = None
    checked_at: datetime | None = None


class TalentOut(TalentSummary):
    summary: str | None = None
    industries: list[str] = Field(default_factory=list)
    companies: list[str] = Field(default_factory=list)
    experiences: list[dict[str, Any]] = Field(default_factory=list)
    education: list[str] = Field(default_factory=list)
    links: list[str] = Field(default_factory=list)
    resume_version: int = 1
    has_resume_file: bool = False
    contact_points: list[ContactPointMasked] = Field(default_factory=list)
    provenance: list[ProvenanceOut] = Field(
        default_factory=list,
        description="The newest evidence first; GET /v1/talent/{talent_id}/provenance "
        "pages through all of it",
    )
    provenance_total: int = Field(0, description="How many evidence entries the record has")
    contactability_detail: list[ContactabilityItem] = Field(default_factory=list)
    pools: list[PoolRef] = Field(default_factory=list)
    kadr: KadrStatusOut | None = Field(None, description="Where the person stands in Kadr")
    snooze_until: datetime | None = None
    retention_until: datetime | None = None
    merged_into: str | None = None
    resana_profile_ref: str | None = None
    off_limits_company: str | None = None
    version: int


class ContactIn(Schema):
    type: Literal["email", "phone"]
    value: str = Field(min_length=3, max_length=200)


class ProvenanceIn(Schema):
    source_type: SourceType = SourceType.MANUAL
    lawful_basis: LawfulBasis
    collected_at: IsoDateTime | None = None
    evidence_ref: str = Field(min_length=3, max_length=300)
    notice_given: StrictBool = False
    description: str | None = Field(default=None, max_length=500)


KnownBasis = Literal[
    LawfulBasis.APPLIED_TO_ORG,
    LawfulBasis.CANDIDATE_SUBMITTED,
    LawfulBasis.REFERRAL_WITH_CONSENT,
    LawfulBasis.EXPLICIT_CONSENT,
]


class EvidenceIn(Schema):
    source_type: SourceType = SourceType.MANUAL
    lawful_basis: KnownBasis
    collected_at: IsoDateTime | None = None
    evidence_ref: str = Field(min_length=3, max_length=300)
    notice_given: StrictBool = False
    description: str | None = Field(default=None, max_length=500)


class TalentCreate(Schema):
    name_fa: str | None = Field(default=None, max_length=200)
    name_en: str | None = Field(default=None, max_length=200)
    headline: str | None = Field(default=None, max_length=300)
    city: str | None = Field(default=None, max_length=100)
    remote_ok: StrictBool | None = None
    experience_years: Annotated[int, Field(ge=0, le=60), json_int] | None = None
    skills: list[str] = Field(default_factory=list, max_length=50)
    contacts: list[ContactIn] = Field(default_factory=list, max_length=10)
    provenance: ProvenanceIn

    model_config = ConfigDict(
        json_schema_extra={
            "anyOf": [
                {
                    "required": ["name_fa"],
                    "properties": {"name_fa": {"type": "string", "pattern": r"\S"}},
                },
                {
                    "required": ["name_en"],
                    "properties": {"name_en": {"type": "string", "pattern": r"\S"}},
                },
            ]
        }
    )

    @model_validator(mode="after")
    def _named(self) -> TalentCreate:
        if not ((self.name_fa or "").strip() or (self.name_en or "").strip()):
            raise ValueError("a name is required")
        return self


class TalentPatch(PatchSchema):
    clearable = frozenset(
        {"city", "experience_years", "headline", "owner_id", "remote_ok", "summary"}
    )

    name_fa: str | None = Field(default=None, max_length=200, pattern=r"\S")
    name_en: str | None = Field(default=None, max_length=200, pattern=r"\S")
    headline: str | None = Field(default=None, max_length=300)
    city: str | None = Field(default=None, max_length=100)
    remote_ok: StrictBool | None = None
    experience_years: Annotated[int, Field(ge=0, le=60), json_int] | None = None
    skills: list[str] | None = Field(default=None, max_length=50)
    summary: str | None = Field(default=None, max_length=4000)
    owner_id: Ref | None = None


class TimelineOut(ORM):
    id: str
    kind: str
    ref: str | None
    summary: str | None
    meta: dict[str, Any]
    actor_id: str | None
    at: datetime


class NoteIn(Schema):
    body: str = Field(min_length=1, max_length=5000)
    visibility: Literal["team", "private"] = "team"


class NotePatch(PatchSchema):
    body: str = Field(min_length=1, max_length=5000)


class NoteOut(ORM):
    id: str
    talent_id: str
    author_id: str
    body: str
    visibility: str
    created_at: datetime
    updated_at: datetime


class NextTask(Schema):
    kind: TaskKind = TaskKind.FOLLOW_UP
    due_at: IsoDateTime
    title: str | None = Field(default=None, max_length=300)


class InteractionIn(Schema):
    kind: Literal["call", "meeting", "note"]
    occurred_at: IsoDateTime
    summary: str = Field(min_length=1, max_length=1000)
    next_task: NextTask | None = None


class InteractionOut(Schema):
    timeline_event_id: str
    task_id: str | None
    last_interaction_at: datetime | None


class ContactValue(Schema):
    id: str
    type: str
    value: str
    verified: bool
    bounced: bool


class ContactsOut(Schema):
    items: list[ContactValue]
    remaining_today: int


class ResumeOut(Schema):
    format: Literal["url", "text"]
    url: str | None = None
    text: str | None = None
    resume_date: date | None = None
    resume_version: int


TalentIds = Annotated[list[Ref], Field(min_length=1, max_length=1000)]


class TagBulk(Schema):
    talent_ids: TalentIds
    action: Literal["tag", "untag"]
    tag_id: Ref


class PoolBulk(Schema):
    talent_ids: TalentIds
    action: Literal["add_to_pool", "remove_from_pool"]
    pool_id: Ref


class ArchiveBulk(Schema):
    talent_ids: TalentIds
    action: Literal["archive"]


class TaskBulk(Schema):
    talent_ids: TalentIds
    action: Literal["task"]
    task: NextTask


class CampaignBulk(Schema):
    talent_ids: TalentIds
    action: Literal["add_to_campaign"]
    campaign_id: Ref


BulkAction = TagBulk | PoolBulk | ArchiveBulk | TaskBulk | CampaignBulk


class BulkIn(RootModel[Annotated[BulkAction, Field(discriminator="action")]]):
    @model_validator(mode="after")
    def _distinct_people(self) -> BulkIn:
        if len(set(self.root.talent_ids)) != len(self.root.talent_ids):
            raise ValueError("Include each person only once in talent_ids")
        return self


class BulkRow(Schema):
    talent_id: str
    ok: bool
    error: str | None = None


class BulkOut(Schema):
    action: str
    succeeded: int
    failed: int
    results: list[BulkRow]


class MergeSuggestionOut(Schema):
    id: str
    a: TalentSummary
    b: TalentSummary
    signals: list[dict[str, Any]]
    score: float
    status: str
    created_at: datetime


class MergeIn(Schema):
    other_id: Ref
    choices: dict[str, Literal["a", "b"]] = Field(default_factory=dict)
    suggestion_id: Ref | None = None


class MergeOut(Schema):
    survivor_id: str
    merged_id: str
    merge_id: str
    contactability: dict[str, str]


class UnmergeIn(Schema):
    merge_id: Ref | None = None


class StatusChangeOut(Schema):
    id: str
    status: str
    contactability: dict[str, str]
