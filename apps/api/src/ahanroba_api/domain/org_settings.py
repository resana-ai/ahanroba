from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StringConstraints, model_validator

from ahanroba_common.jsontypes import json_int

SYSTEM_FREQUENCY_DAYS = 30
SYSTEM_MAX_RETENTION_MONTHS = 24
SYSTEM_MIN_STEP_GAP_DAYS = 3


Clock = Annotated[str, Field(pattern=r"^([01][0-9]|2[0-3]):[0-5][0-9]$")]
StepGapDays = Annotated[int, Field(ge=SYSTEM_MIN_STEP_GAP_DAYS, le=30), json_int]
FrequencyCapDays = Annotated[int, Field(ge=SYSTEM_FREQUENCY_DAYS, le=365), json_int]
RetentionMonths = Annotated[int, Field(ge=3, le=SYSTEM_MAX_RETENTION_MONTHS), json_int]
LeadDays = Annotated[int, Field(ge=7, le=180), json_int]
NurtureCap = Annotated[int, Field(ge=0, le=500), json_int]
LargeCampaign = Annotated[int, Field(ge=1, le=500), json_int]
SmsCap = Annotated[int, Field(ge=0, le=5000), json_int]
ExportCap = Annotated[int, Field(ge=0, le=5000), json_int]
Signature = Annotated[str, Field(max_length=500)]
SnoozeMonths = Literal[3, 6, 12]
Autonomy = Literal["human_approval", "autonomous_within_limits"]
NotificationEvent = Literal[
    "reply_interested",
    "import_finished",
    "shortlist_ready",
    "campaign_pending_approval",
    "saved_search_alert",
    "task_due",
]
NotificationChannel = Literal["in_app", "push", "email"]
Notifications = dict[NotificationEvent, list[NotificationChannel]]


def default_notifications() -> Notifications:
    return {
        "reply_interested": ["in_app", "push", "email"],
        "import_finished": ["in_app", "email"],
        "shortlist_ready": ["in_app", "push", "email"],
        "campaign_pending_approval": ["in_app", "email"],
        "saved_search_alert": ["email"],
        "task_due": ["in_app", "push"],
    }


KadrClosedStage = Literal["keep", "new", "not_now"]
KadrOrg = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_-]{3,64}$")]


class OrgSettings(BaseModel):
    model_config = ConfigDict(json_schema_serialization_defaults_required=True)

    send_hours_start: Clock = "09:00"
    send_hours_end: Clock = "21:00"
    skip_fridays: StrictBool = True
    skip_holidays: StrictBool = True
    min_step_gap_days: StepGapDays = 3
    frequency_cap_days: FrequencyCapDays = 30
    not_now_default_months: SnoozeMonths = 3
    retention_months: RetentionMonths = 24
    re_permission_lead_days: LeadDays = 60
    open_tracking: StrictBool = False
    nurture_autonomy: Autonomy = "human_approval"
    nurture_daily_cap: NurtureCap = 50
    large_campaign_threshold: LargeCampaign = 500
    sms_daily_cap: SmsCap = 500
    export_daily_records: ExportCap = 5000
    kadr_enabled: StrictBool = False
    kadr_org_id: KadrOrg | None = None
    kadr_closed_stage: KadrClosedStage = "keep"
    org_signature: Signature | None = None
    locale: Literal["en", "fa"] = "en"

    @model_validator(mode="after")
    def _hours(self) -> OrgSettings:
        if self.send_hours_start >= self.send_hours_end:
            raise ValueError("send window must start before it ends")
        return self


class OrgSettingsPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    send_hours_start: Clock | None = None
    send_hours_end: Clock | None = None
    skip_fridays: StrictBool | None = None
    skip_holidays: StrictBool | None = None
    min_step_gap_days: StepGapDays | None = None
    frequency_cap_days: FrequencyCapDays | None = None
    not_now_default_months: SnoozeMonths | None = None
    retention_months: RetentionMonths | None = None
    re_permission_lead_days: LeadDays | None = None
    open_tracking: StrictBool | None = None
    nurture_autonomy: Autonomy | None = None
    nurture_daily_cap: NurtureCap | None = None
    large_campaign_threshold: LargeCampaign | None = None
    sms_daily_cap: SmsCap | None = None
    export_daily_records: ExportCap | None = None
    kadr_enabled: StrictBool | None = None
    kadr_org_id: KadrOrg | None = None
    kadr_closed_stage: KadrClosedStage | None = None
    org_signature: Signature | None = None
    locale: Literal["en", "fa"] | None = None


class UserSettings(BaseModel):
    model_config = ConfigDict(json_schema_serialization_defaults_required=True)

    locale: Literal["en", "fa"] = "en"
    calendar: Literal["jalali", "gregorian"] = "gregorian"
    signature: Signature | None = None
    alert_schedule: Literal["daily", "weekly"] = "daily"
    notifications: Notifications = Field(default_factory=default_notifications)


class UserSettingsPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    locale: Literal["en", "fa"] | None = None
    calendar: Literal["jalali", "gregorian"] | None = None
    signature: Signature | None = None
    alert_schedule: Literal["daily", "weekly"] | None = None
    notifications: Notifications | None = None


# Ahanroba's notices by the topics a person chooses once in Core (e-mail, chats, SMS); a notice
# without a topic stays in the bell
TOPICS = {
    "campaign_approved": "approval_requested",
    "campaign_pending_approval": "approval_requested",
    "campaign_rejected": "approval_requested",
    "contact_request_accepted": "message",
    "import_finished": "automation",
    "import_mapping": "automation",
    "import_ready": "automation",
    "mission_brief": "agent_run",
    "outreach_lifted": "automation",
    "outreach_suspended": "deadline",
    "re_permission_suggested": "deadline",
    "reply_interested": "message",
    "saved_search_alert": "candidate_step",
    "sender_suspended": "deadline",
    "shortlist_ready": "agent_run",
    "task_due": "deadline",
    "task_due_soon": "deadline",
}


def topic_of(kind: str) -> str | None:
    return TOPICS.get(kind)


def hidden_in_app(settings: UserSettings) -> list[str]:
    return sorted(k for k, channels in settings.notifications.items() if "in_app" not in channels)


def _merge(current: BaseModel, patch: BaseModel) -> dict[str, object]:
    merged = current.model_dump()
    for key, value in patch.model_dump(exclude_unset=True).items():
        if value is None:
            merged.pop(key, None)
        else:
            merged[key] = value
    return merged


def apply_patch(current: OrgSettings, patch: OrgSettingsPatch) -> OrgSettings:
    return OrgSettings.model_validate(_merge(current, patch))


def apply_user_patch(current: UserSettings, patch: UserSettingsPatch) -> UserSettings:
    return UserSettings.model_validate(_merge(current, patch))
