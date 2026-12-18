from datetime import datetime
from typing import Literal

from pydantic import Field, StrictBool

from ahanroba_api.schemas.common import PatchSchema, Schema

SubscribableEvent = Literal[
    "ahanroba.talent.imported",
    "ahanroba.shortlist.ready",
    "ahanroba.campaign.replied",
    "ahanroba.pool.stage_changed",
]
DeliveryStatus = Literal["pending", "delivered", "failed"]
PORT = r"(6553[0-5]|655[0-2][0-9]|65[0-4][0-9]{2}|6[0-4][0-9]{3}|[1-5][0-9]{4}|[1-9][0-9]{0,3})"
URL_PATTERN = rf"^https?://[A-Za-z0-9][A-Za-z0-9.-]*(:{PORT})?(/[!-~]*)?$"
URL_HELP = (
    "HTTPS URL that receives events; internationalised domain names in their ASCII form. "
    "Private, loopback and reserved addresses are refused"
)


class WebhookIn(Schema):
    url: str = Field(min_length=8, max_length=2000, pattern=URL_PATTERN, description=URL_HELP)
    description: str | None = Field(default=None, max_length=500)
    event_types: list[SubscribableEvent] = Field(min_length=1, max_length=20)


class WebhookPatch(PatchSchema):
    clearable = frozenset({"description"})

    url: str | None = Field(
        default=None, min_length=8, max_length=2000, pattern=URL_PATTERN, description=URL_HELP
    )
    description: str | None = Field(default=None, max_length=500)
    event_types: list[SubscribableEvent] | None = Field(default=None, min_length=1, max_length=20)
    enabled: StrictBool | None = None


class WebhookOut(Schema):
    id: str
    url: str
    description: str | None
    event_types: list[str]
    enabled: bool
    disabled_reason: Literal["manual", "failing", "gone"] | None
    failing_since: datetime | None
    secret_hint: str = Field(description="The signing secret's last characters")
    previous_secret_expires_at: datetime | None = Field(
        description="Until then deliveries are also signed with the previous secret"
    )
    created_by: str
    created_at: datetime
    version: int


class WebhookCreated(WebhookOut):
    secret: str = Field(description="Shown only now; verify webhook-signature with it")


class WebhookSecretOut(Schema):
    secret: str = Field(description="Shown only now; verify webhook-signature with it")
    previous_secret_expires_at: datetime | None


class WebhookDeliveryOut(Schema):
    id: str
    event_id: str
    event_type: str
    status: DeliveryStatus
    attempts: int
    next_attempt_at: datetime | None
    last_attempt_at: datetime | None
    last_status_code: int | None
    last_error: str | None
    last_duration_ms: int | None
    created_at: datetime
    delivered_at: datetime | None
