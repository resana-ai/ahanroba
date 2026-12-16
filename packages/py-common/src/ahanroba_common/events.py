import json
from datetime import UTC, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from ahanroba_common.ids import ID_PATTERN, new_id

SOURCE_API = "//ahanroba.resana.ai/api"
SOURCE_IMPORT = "//ahanroba.resana.ai/import"
SOURCE_AGENT = "//ahanroba.resana.ai/agent"
SOURCE_CORE = "//api.resana.ai"


class Topics:
    TALENT = "ahanroba.talent"
    SHORTLIST = "ahanroba.shortlist"
    CAMPAIGN = "ahanroba.campaign"
    POOL = "ahanroba.pool"
    INT_IMPORTS = "ahanroba-int.imports"
    INT_MISSIONS = "ahanroba-int.missions"
    INT_INDEX = "ahanroba-int.index"
    INT_EXPORTS = "ahanroba-int.exports"
    INT_NOTIFICATIONS = "ahanroba-int.notifications"
    CORE_MESSAGE = "core.message"
    CORE_CONTACT = "core.contact"
    CORE_APPROVAL = "core.approval"
    CORE_PROFILE = "core.profile"
    CORE_CONSENT = "core.consent"
    CORE_DSR = "core.dsr"
    CORE_USER = "core.user"
    CORE_MEMBER = "core.member"
    CORE_AGENT = "core.agent"
    CORE_ENTITLEMENT = "core.entitlement"
    CORE_ALL = (
        CORE_MESSAGE,
        CORE_CONTACT,
        CORE_APPROVAL,
        CORE_PROFILE,
        CORE_CONSENT,
        CORE_DSR,
        CORE_USER,
        CORE_MEMBER,
        CORE_AGENT,
        CORE_ENTITLEMENT,
    )


class CloudEvent(BaseModel):
    model_config = ConfigDict(extra="allow")
    specversion: Literal["1.0"] = "1.0"
    id: str
    source: str
    type: str
    subject: str | None = None
    time: datetime
    datacontenttype: str = "application/json"
    tenantid: str | None = None
    data: dict[str, Any] = Field(default_factory=dict)

    def to_bytes(self) -> bytes:
        return self.model_dump_json(exclude_none=True).encode()

    @classmethod
    def from_bytes(cls, raw: bytes) -> CloudEvent:
        return cls.model_validate(json.loads(raw))


def make_event(
    type_: str,
    data: BaseModel | dict[str, Any],
    *,
    source: str = SOURCE_API,
    subject: str | None = None,
    tenant_id: str | None = None,
    event_id: str | None = None,
) -> CloudEvent:
    payload = data.model_dump(mode="json") if isinstance(data, BaseModel) else data
    return CloudEvent(
        id=event_id or new_id("evt"),
        source=source,
        type=type_,
        subject=subject,
        time=datetime.now(UTC),
        tenantid=tenant_id,
        data=payload,
    )


class TalentImported(BaseModel):
    batch_id: str
    tenant_id: str
    created: int
    merged: int
    failed: int
    unknown_basis: int
    source_type: str


class ShortlistSources(BaseModel):
    own: int
    network: int


class ShortlistReady(BaseModel):
    mission_id: str
    tenant_id: str
    items_count: int
    sources: ShortlistSources
    status: Literal["shortlist_ready", "budget_exhausted"]
    approval_request_id: str | None = None


ReplyClass = Literal[
    "interested", "not_now", "not_interested", "unsubscribe", "auto_reply", "other"
]


class CampaignReplied(BaseModel):
    campaign_id: str
    enrollment_id: str
    talent_id: str
    channel: str
    reply_class: ReplyClass
    replied_at: datetime


PoolStage = Literal[
    "new", "contacted", "replied", "interested", "not_now", "not_a_fit", "handed_off"
]


class PoolStageChanged(BaseModel):
    pool_id: str
    tenant_id: str
    talent_ref: str
    from_stage: PoolStage
    to_stage: PoolStage
    changed_by: str | None = Field(description="User who moved the person; null when automatic")
    reason: str = Field(description="manual, message_delivered, reply:<class> or kadr")
    changed_at: datetime


PUBLIC_EVENTS: dict[str, tuple[str, type[BaseModel]]] = {
    "ahanroba.talent.imported": (Topics.TALENT, TalentImported),
    "ahanroba.shortlist.ready": (Topics.SHORTLIST, ShortlistReady),
    "ahanroba.campaign.replied": (Topics.CAMPAIGN, CampaignReplied),
    "ahanroba.pool.stage_changed": (Topics.POOL, PoolStageChanged),
}


def event_schema(type_: str) -> dict[str, Any]:
    topic, model = PUBLIC_EVENTS[type_]
    data = model.model_json_schema(mode="serialization", ref_template="#/$defs/{model}")
    defs = data.pop("$defs", {})
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": f"https://ahanroba.resana.ai/contracts/events/{type_}.json",
        "title": type_,
        "description": f"CloudEvents 1.0 envelope published on the {topic} topic",
        "type": "object",
        "required": ["specversion", "id", "source", "type", "time", "tenantid", "data"],
        "properties": {
            "specversion": {"const": "1.0"},
            "id": {"type": "string", "pattern": ID_PATTERN},
            "source": {"type": "string"},
            "type": {"const": type_},
            "subject": {"type": "string"},
            "time": {"type": "string", "format": "date-time"},
            "datacontenttype": {"const": "application/json"},
            "tenantid": {"type": "string"},
            "data": data,
        },
        "$defs": defs,
        "x-topic": topic,
    }
