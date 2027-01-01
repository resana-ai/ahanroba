from datetime import date, datetime
from typing import Annotated, Any, Literal

from pydantic import ConfigDict, Field, StrictBool, field_validator, model_validator

from ahanroba_api.domain import files
from ahanroba_api.domain.enums import (
    AlertCadence,
    CampaignGoal,
    Channel,
    LawfulBasis,
    PoolStage,
    PoolVisibility,
    SearchScope,
    SourceType,
    TaskKind,
    TaskStatus,
)
from ahanroba_api.schemas.common import ORM, Money, PatchSchema, Reason, Schema, TalentSummary
from ahanroba_common.ids import Ref
from ahanroba_common.jsontypes import IsoDate, IsoDateTime, JsonInt, json_int


class DeclaredBasis(Schema):
    lawful_basis: LawfulBasis
    source_type: SourceType = SourceType.CV_UPLOAD
    collected_from: IsoDate | None = None
    collected_to: IsoDate | None = None
    source_description: str = Field(min_length=3, max_length=500)

    @model_validator(mode="after")
    def _range(self) -> DeclaredBasis:
        if self.collected_from and self.collected_to and self.collected_from > self.collected_to:
            raise ValueError("collected_from must be on or before collected_to")
        return self


class Attestation(Schema):
    not_purchased_or_scraped: Literal[True]


class FileSpec(Schema):
    name: str = Field(min_length=1, max_length=300, pattern=files.NAME_PATTERN)
    size: JsonInt = Field(gt=0, le=2 * 1024**3)
    content_type: str | None = Field(default=None, max_length=120)
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


class ImportCreate(Schema):
    name: str | None = Field(default=None, max_length=200)
    declared_basis: DeclaredBasis
    attestation: Attestation
    files: list[FileSpec] = Field(min_length=1, max_length=50)


class FilesIn(Schema):
    files: list[FileSpec] = Field(default_factory=list, max_length=50)


class PartIn(Schema):
    part_number: JsonInt = Field(ge=1, le=10000)
    etag: str


class CompleteIn(Schema):
    parts: list[PartIn] = Field(default_factory=list)


class UploadInstruction(Schema):
    file_id: str
    name: str
    method: Literal["put", "multipart", "done"]
    url: str | None = None
    upload_id: str | None = None
    part_urls: list[str] = Field(default_factory=list)
    uploaded_parts: list[int] = Field(default_factory=list)
    part_size: int


class UploadPlan(Schema):
    method: Literal["multipart"] = "multipart"
    part_size_mb: int
    urls_endpoint: str
    expires_at: datetime
    files: list[UploadInstruction]


class ImportFileOut(ORM):
    id: str
    filename: str
    kind: str
    size: int
    status: str


class ImportOut(Schema):
    id: str
    name: str | None
    status: str
    source_type: str
    declared_basis: dict[str, Any]
    attestation: dict[str, Any]
    stats: dict[str, int]
    progress: dict[str, Any]
    mapping: dict[str, str] | None
    mapping_proposal: dict[str, Any] | None
    preview_rows: list[list[Any]] | None
    dropped_columns: list[str]
    error_summary: list[dict[str, Any]]
    files: list[ImportFileOut]
    created_by: str
    created_at: datetime
    committed_at: datetime | None
    revert_until: datetime | None
    version: int


class ImportCreated(ImportOut):
    upload: UploadPlan


class MappingIn(Schema):
    mapping: dict[str, str]


class ErrorsOut(Schema):
    url: str | None
    count: int


class SearchFilters(Schema):
    model_config = ConfigDict(extra="allow")

    roles: list[str] = Field(default_factory=list)
    seniority: str | None = None
    skills: list[str] = Field(default_factory=list)
    locations: list[str] = Field(default_factory=list)
    remote_ok: StrictBool | None = None
    min_years: Annotated[int, Field(ge=0, le=50), json_int] | None = None
    industries: list[str] = Field(default_factory=list)
    pool_id: Ref | None = None
    tag_ids: list[Ref] = Field(default_factory=list)
    sources: list[str] = Field(default_factory=list)
    contactable_only: StrictBool = False
    include_archived: StrictBool = False
    fresh_within_months: Annotated[int, Field(ge=1, le=240), json_int] | None = None


class SearchIn(Schema):
    query: str = Field(default="", max_length=500)
    scope: SearchScope = SearchScope.BOTH
    filters: SearchFilters | None = None
    use_parsed: StrictBool = True
    limit: JsonInt = Field(default=20, ge=1, le=50)


class OwnResult(TalentSummary):
    score: float
    reasons: list[Reason] = Field(default_factory=list)
    off_limits_company: str | None = None
    pool_ids: list[str] = Field(default_factory=list)


class NetworkResult(Schema):
    network_ref: str
    headline: str | None = None
    city: str | None = None
    remote_ok: bool | None = None
    experience_years: int | None = None
    skills: list[str] = Field(default_factory=list)
    industries: list[str] = Field(default_factory=list)
    summary: str | None = None
    visible_fields: list[str] = Field(default_factory=list)
    contactability: dict[str, str] = Field(default_factory=dict)
    viewed: bool = False
    request_status: str | None = None


class Facet(Schema):
    key: str
    label: str
    count: int


class OwnSection(Schema):
    total: int
    items: list[OwnResult]
    facets: dict[str, list[Facet]] = Field(default_factory=dict)


class NetworkSection(Schema):
    total: int
    items: list[NetworkResult]
    available: bool = True


class SearchOut(Schema):
    search_id: str
    parsed_filters: dict[str, Any]
    filter_labels: dict[str, dict[str, str]] = Field(default_factory=dict)
    semantic_text: str | None = None
    own: OwnSection | None = None
    network: NetworkSection | None = None
    next_cursor: str | None = None
    degraded: bool = False


class ParseIn(Schema):
    query: str = Field(min_length=1, max_length=500)


class ParseOut(Schema):
    parsed_filters: dict[str, Any]
    filter_labels: dict[str, dict[str, str]] = Field(default_factory=dict)
    semantic_text: str
    degraded: bool = False


class SavedSearchIn(Schema):
    name: str = Field(min_length=1, max_length=200)
    query_text: str = Field(default="", max_length=500)
    filters: dict[str, Any] = Field(default_factory=dict)
    scope: SearchScope = SearchScope.OWN
    alert: AlertCadence = AlertCadence.NONE


class SavedSearchPatch(PatchSchema):
    name: str | None = Field(default=None, min_length=1, max_length=200, pattern=r"\S")
    alert: AlertCadence | None = None
    filters: dict[str, Any] | None = None


class SavedSearchOut(ORM):
    id: str
    name: str
    query_text: str
    filters: dict[str, Any]
    scope: str
    alert: str
    last_alert_at: datetime | None
    last_alert_count: int
    created_at: datetime


class NetworkProfileOut(Schema):
    network_ref: str
    profile_id: str
    headline: str | None = None
    city: str | None = None
    remote_ok: bool | None = None
    experience_years: int | None = None
    skills: list[str] = Field(default_factory=list)
    industries: list[str] = Field(default_factory=list)
    summary: str | None = None
    visible_fields: list[str] = Field(default_factory=list)
    charged: bool
    views_remaining: int
    request_status: str | None = None


class ContactRequestIn(Schema):
    profile_id: Ref = Field(min_length=3, max_length=64)
    message: str = Field(min_length=10, max_length=500)


class ContactRequestOut(ORM):
    id: str
    resana_profile_id: str
    message: str
    status: str
    conversation_ref: str | None
    talent_id: str | None
    created_at: datetime
    expires_at: datetime
    decided_at: datetime | None


class PoolIn(Schema):
    name: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=1000)
    visibility: PoolVisibility = PoolVisibility.PRIVATE
    shared_with_hiring_managers: StrictBool = False


class PoolPatch(PatchSchema):
    clearable = frozenset({"description"})

    name: str | None = Field(default=None, min_length=1, max_length=200, pattern=r"\S")
    description: str | None = Field(default=None, max_length=1000)
    visibility: PoolVisibility | None = None
    shared_with_hiring_managers: StrictBool | None = None


class PoolOut(Schema):
    id: str
    name: str
    description: str | None
    visibility: str
    shared_with_hiring_managers: bool
    owner_id: str
    mission_id: str | None
    member_count: int
    stage_counts: dict[PoolStage, int] = Field(
        description="Members per engagement stage; stages without members are omitted"
    )
    created_at: datetime
    version: int


class MembersIn(Schema):
    talent_refs: list[str] = Field(min_length=1, max_length=1000)
    note: str | None = Field(default=None, max_length=500)


class MemberOut(Schema):
    talent_ref: str
    source: str
    note: str | None
    added_by: str | None
    added_at: datetime
    stage: PoolStage
    stage_changed_at: datetime | None
    stage_changed_by: str | None = Field(description="Null when the stage moved automatically")
    stage_reason: str | None
    talent: TalentSummary | None = None
    network: dict[str, Any] | None = None


class MembersAdded(Schema):
    added: list[str]
    skipped: list[dict[str, str]]


class StageMoveIn(Schema):
    talent_refs: list[str] = Field(min_length=1, max_length=500)
    stage: PoolStage


class StageMoved(Schema):
    moved: list[str]
    skipped: list[dict[str, str]]


class ViewIn(Schema):
    name: str = Field(min_length=1, max_length=200)
    page: Literal["talent", "search", "pool", "inbox", "tasks"] = "talent"
    filters: dict[str, Any] = Field(default_factory=dict)
    columns: list[str] = Field(default_factory=list)
    shared: StrictBool = False


class ViewOut(ORM):
    id: str
    name: str
    page: str
    filters: dict[str, Any]
    columns: list[str]
    shared: bool
    owner_id: str
    created_at: datetime


class TaskIn(Schema):
    talent_id: Ref | None = None
    assignee_id: Ref | None = None
    kind: TaskKind = TaskKind.FOLLOW_UP
    title: str = Field(min_length=1, max_length=300)
    due_at: IsoDateTime | None = None


class TaskPatch(PatchSchema):
    clearable = frozenset({"due_at"})

    status: TaskStatus | None = None
    due_at: IsoDateTime | None = None
    assignee_id: Ref | None = None
    title: str | None = Field(default=None, min_length=1, max_length=300, pattern=r"\S")


class TaskOut(Schema):
    id: str
    talent_id: str | None
    talent_name: str | None = None
    assignee_id: str
    kind: str
    title: str
    due_at: datetime | None
    status: str
    overdue: bool
    created_at: datetime
    source_ref: str | None


class AudienceRef(Schema):
    kind: Literal["pool", "talent_ids", "mission", "re_permission"]
    pool_id: Ref | None = None
    talent_ids: list[Ref] = Field(default_factory=list, max_length=5000)
    mission_id: Ref | None = None


class CampaignIn(Schema):
    name: str = Field(min_length=1, max_length=200)
    goal: CampaignGoal = CampaignGoal.OUTREACH
    role_title: str | None = Field(default=None, max_length=200)
    audience: AudienceRef
    sender_id: Ref | None = None
    locale: Literal["en", "fa"] | None = None


class CampaignPatch(PatchSchema):
    clearable = frozenset({"note_for_approver", "role_title", "sender_id"})

    name: str | None = Field(default=None, min_length=1, max_length=200, pattern=r"\S")
    role_title: str | None = Field(default=None, max_length=200)
    audience: AudienceRef | None = None
    sender_id: Ref | None = None
    note_for_approver: str | None = Field(default=None, max_length=200)


class StepIn(Schema):
    channel: Channel
    delay_days: JsonInt = Field(default=0, ge=0, le=60)
    subject: str | None = Field(default=None, max_length=300)
    body: str = Field(min_length=1, max_length=5000)
    template_id: Ref | None = None
    personalization: StrictBool = True


class StepsIn(Schema):
    steps: list[StepIn] = Field(
        min_length=1, max_length=3, description="Steps in sending order; the first is sent first"
    )


class StepOut(ORM):
    id: str
    order: int
    channel: str
    delay_days: int
    subject: str | None
    body: str
    template_id: str | None
    personalization: bool


class CampaignOut(Schema):
    id: str
    name: str
    goal: str
    role_title: str | None
    status: str
    pause_reason: str | None
    audience: dict[str, Any]
    sender_id: str | None
    owner_id: str
    approval_ref: str | None
    locale: str
    note_for_approver: str | None
    launch_summary: dict[str, Any] | None
    steps: list[StepOut]
    created_at: datetime
    launched_at: datetime | None
    completed_at: datetime | None
    mission_id: str | None
    enrollment_counts: dict[str, int] = Field(default_factory=dict)
    version: int


class SampleMessage(Schema):
    talent_id: str
    display_name: str | None
    channel: str
    subject: str | None
    body: str
    personal_line: str
    personal_line_source: str


class ExcludedPerson(Schema):
    talent_id: str
    display_name: str | None
    reason: str


class AudienceSummary(Schema):
    included: int
    excluded: int
    excluded_by_reason: dict[str, int]


class PreviewOut(Schema):
    audience: AudienceSummary
    samples: list[SampleMessage]
    excluded: list[ExcludedPerson]
    lint: dict[str, Any]
    send_window: dict[str, str]
    estimated_sms_cost: Money
    personalization_available: bool


class PersonalLineIn(Schema):
    talent_id: Ref
    personal_line: str = Field(max_length=500)


class LaunchIn(Schema):
    note_for_approver: str | None = Field(default=None, max_length=200)


class LaunchOut(Schema):
    campaign_id: str
    status: str
    approval_id: str | None
    audience: AudienceSummary
    lint: dict[str, Any]
    send_window: dict[str, str]
    estimated_sms_cost: Money


class EnrollmentOut(Schema):
    id: str
    talent_id: str
    display_name: str | None
    state: str
    channel: str
    last_step: int
    stopped_reason: str | None
    personal_line: str | None
    enrolled_at: datetime


class CampaignStats(Schema):
    totals: dict[str, int]
    by_step: list[dict[str, Any]]
    by_channel: dict[str, dict[str, int]]
    reply_classes: dict[str, int]


class TemplateIn(Schema):
    name: str = Field(min_length=1, max_length=200)
    kind: Literal["outreach", "nurture", "re_permission", "network_request"] = "outreach"
    channel: Channel = Channel.EMAIL
    locale: Literal["en", "fa"] | None = None
    subject: str | None = Field(default=None, max_length=300)
    body: str = Field(min_length=1, max_length=5000)


class TemplatePatch(PatchSchema):
    clearable = frozenset({"subject"})

    name: str | None = Field(default=None, min_length=1, max_length=200, pattern=r"\S")
    subject: str | None = Field(default=None, max_length=300)
    body: str | None = Field(default=None, max_length=5000)


class TemplateOut(ORM):
    id: str
    name: str
    kind: str
    channel: str
    locale: str
    subject: str | None
    body: str
    variables: list[str]
    required_blocks: list[str]
    lint_status: str
    lint_report: dict[str, Any] | None
    version: int
    created_at: datetime


class SenderIn(Schema):
    type: Literal["mailbox", "resana_domain", "sms"]
    name: str | None = Field(default=None, max_length=200)
    connection_id: Ref | None = None


class MailboxConnection(Schema):
    connection_id: str
    address: str
    display_name: str | None
    provider: str
    status: str
    in_use: bool


class SenderPatch(PatchSchema):
    daily_cap: Annotated[int, Field(ge=1, le=2000), json_int] | None = None
    warmup_stage: Annotated[int, Field(ge=0, le=3), json_int] | None = None
    name: str | None = Field(default=None, min_length=1, max_length=200, pattern=r"\S")


class SenderOut(ORM):
    id: str
    type: str
    name: str
    address: str | None
    connection_id: str | None
    owner_id: str | None
    org_level: bool
    daily_cap: int
    warmup_stage: int
    health: str
    unsub_rate_7d: float
    complaint_rate_7d: float
    bounce_rate_7d: float
    sent_7d: int
    version: int


class SenderHealthOut(Schema):
    sender_id: str
    health: str
    unsub_rate_7d: float
    complaint_rate_7d: float
    bounce_rate_7d: float
    sent_7d: int
    thresholds: dict[str, float]


class ReplyOut(Schema):
    id: str
    talent_id: str
    display_name: str | None
    campaign_id: str | None
    campaign_name: str | None
    channel: str
    reply_class: str
    confidence: float
    needs_review: bool
    human_override: str | None
    snooze_until: datetime | None
    body: str | None
    received_at: datetime
    assignee_id: str | None
    handled: bool


class ReturnWindow(Schema):
    first: date
    last: date


class ConfirmReturn(Schema):
    model_config = ConfigDict(extra="forbid")
    return_date: IsoDate = Field(description="Confirmed day of return, within the thread's window.")

    @field_validator("return_date", mode="before")
    @classmethod
    def _date_only(cls, value: object) -> object:
        if isinstance(value, str) and len(value) != 10:
            raise ValueError("Use YYYY-MM-DD without a time")
        return value


class ReplyThread(ReplyOut):
    outbound: list[dict[str, Any]] = Field(default_factory=list)
    confirmed_return_date: date | None = None
    return_window: ReturnWindow | None = None


class ClassifyIn(Schema):
    reply_class: Literal[
        "interested", "not_now", "not_interested", "unsubscribe", "auto_reply", "other"
    ]
    snooze_until: IsoDate | None = None


class AssignIn(Schema):
    assignee_id: Ref


class DirectMessageIn(Schema):
    channel: Channel = Channel.EMAIL
    subject: str | None = Field(default=None, max_length=300)
    body: str = Field(min_length=1, max_length=5000)
    locale: Literal["en", "fa"] | None = None


class DirectMessageOut(Schema):
    message_id: str
    status: str
    channel: str


MissionSource = Literal["own", "network"]
BOTH_SOURCES: tuple[MissionSource, ...] = ("own", "network")


class Budget(Schema):
    max_assessed: JsonInt = Field(default=200, ge=10, le=2000)
    max_ai_cost: JsonInt = Field(default=2_000_000, ge=10_000, le=100_000_000)


class MissionIn(Schema):
    title: str | None = Field(default=None, max_length=200)
    brief: str = Field(min_length=10, max_length=4000)
    must_have: list[str] = Field(default_factory=list, max_length=15)
    nice_to_have: list[str] = Field(default_factory=list, max_length=15)
    target_count: JsonInt = Field(default=25, ge=10, le=100)
    sources: list[MissionSource] = Field(default_factory=lambda: list(BOTH_SOURCES))
    off_limits: list[str] = Field(default_factory=list, max_length=50)
    budget: Budget = Field(default_factory=Budget)


class BriefConfirmIn(Schema):
    requirements: list[dict[str, str]] | None = None
    queries: list[str] | None = Field(default=None, max_length=8)


class MissionOut(Schema):
    id: str
    title: str
    brief: str
    must_have: list[str]
    nice_to_have: list[str]
    sources: list[str]
    off_limits: list[str]
    target_count: int
    budget: dict[str, Any]
    status: str
    status_reason: str | None
    retry_mode: Literal["plan", "run", "review"] | None = Field(
        None,
        description="For paused missions, retry planning, continue an approved run, or wait for a person.",
    )
    progress: dict[str, Any]
    brief_preview: dict[str, Any] | None
    pool_id: str | None
    agent_run_ref: str | None = Field(
        None, description="The sourcing agent's run in Resana Core (state, ledger, approvals)"
    )
    approval_request_id: str | None = Field(
        None, description="Core approval request for the shortlist review, once it is ready"
    )
    created_by: str
    created_at: datetime
    completed_at: datetime | None
    shortlist_counts: dict[str, int] = Field(default_factory=dict)
    version: int


class ShortlistItemOut(Schema):
    id: str
    talent_ref: str | None
    source: str
    rank: int
    score: float
    display_name: str | None = None
    headline: str | None
    reasons: list[dict[str, Any]]
    gaps: list[str]
    evidence: list[dict[str, Any]]
    contactability: dict[str, str]
    freshness: str | None
    draft_message: str | None
    edited_message: str | None
    decision: str


type ReviewCriterion = Annotated[str, Field(min_length=1, max_length=220)]


class MatchReviewIn(Schema):
    must_have: list[ReviewCriterion] | None = Field(default=None, max_length=15)
    nice_to_have: list[ReviewCriterion] | None = Field(default=None, max_length=15)


class MatchProof(Schema):
    requirement: str
    field: str
    value: str


class CriterionReview(Schema):
    must_have: list[str]
    nice_to_have: list[str]
    covered: int
    missing: list[str]
    evidence: list[MatchProof]


class MatchReview(Schema):
    profile_ref: str
    charged: bool
    before: CriterionReview
    after: CriterionReview


class DecisionIn(Schema):
    decision: Literal["approved", "edited", "discarded"]
    edited_message: str | None = Field(default=None, max_length=2000)


class BulkDecisionIn(Schema):
    item_ids: list[Ref] = Field(min_length=1, max_length=100)
    decision: Literal["approved", "discarded"]


class MissionTemplateIn(Schema):
    name: str = Field(min_length=1, max_length=200)
    brief: str = Field(min_length=10, max_length=4000)
    must_have: list[str] = Field(default_factory=list)
    nice_to_have: list[str] = Field(default_factory=list)
    target_count: JsonInt = Field(default=25, ge=10, le=100)


class MissionTemplateOut(ORM):
    id: str
    name: str
    brief: str
    must_have: list[str]
    nice_to_have: list[str]
    target_count: int
    created_at: datetime


class OffLimitsIn(Schema):
    company_name: str = Field(min_length=2, max_length=200)
    reason: str | None = Field(default=None, max_length=300)
    until: IsoDateTime | None = None


class OffLimitsOut(ORM):
    id: str
    company_name: str
    reason: str | None
    until: datetime | None
    created_by: str
    created_at: datetime


class ExportIn(Schema):
    pool_id: Ref | None = None
    talent_ids: list[Ref] = Field(default_factory=list, max_length=5000)
    include_contacts: StrictBool = False


class ExportOut(ORM):
    id: str
    status: str
    row_count: int
    watermark: str
    expires_at: datetime | None
    created_at: datetime
    url: str | None = None


class ApprovalOut(Schema):
    approval_id: str
    kind: str | None
    subject_ref: str | None
    title: str | None
    summary: str | None
    payload: dict[str, Any]
    status: str
    requested_by: str | None
    created_at: str
    can_decide: bool


class ApprovalDecisionIn(Schema):
    decision: Literal["approved", "rejected", "changes_requested"]
    note: str | None = Field(default=None, max_length=500)


class NotificationOut(ORM):
    id: str
    kind: str
    title: str
    body: str | None
    link: str | None
    read_at: datetime | None
    created_at: datetime


class MemberInfo(Schema):
    user_id: str
    name: str
    name_en: str | None = None
    title: str | None = None
    role: str


class MeOut(Schema):
    shared_org_id: str | None = None
    user_id: str
    org_id: str
    org_name: str | None
    role: str
    name: str | None
    permissions: list[str]
    settings: dict[str, Any]
    plan: str | None


class NotificationsReadIn(Schema):
    ids: list[str] | None = Field(
        default=None, max_length=500, description="Notifications to mark read; null marks all"
    )


class KadrJobOut(Schema):
    id: str = Field(min_length=3, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
    title: str = Field(min_length=1, max_length=200)
    city: str | None = Field(default=None, max_length=120)
    status: Literal["open", "paused"]


class KadrJobList(Schema):
    items: list[KadrJobOut]
    next_cursor: str | None = Field(default=None, min_length=1, max_length=512)


class KadrTransferIn(Schema):
    job_id: str = Field(min_length=3, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")


class KadrTransferOut(Schema):
    application_id: str
    candidate_id: str | None = None
    job_id: str
    duplicate: bool
