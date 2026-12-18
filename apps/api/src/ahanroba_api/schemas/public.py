from datetime import datetime
from typing import Annotated, Literal

from pydantic import Field, RootModel

from ahanroba_api.schemas.common import Schema
from ahanroba_common.ids import Ref


class ChannelPreference(Schema):
    channel: str
    masked: str | None
    state: Literal["subscribed", "unsubscribed", "snoozed", "unavailable"]


class PreferencePageOut(Schema):
    org_name: str
    provenance: str
    channels: list[ChannelPreference]
    snoozed_until: datetime | None
    re_permission_requested: bool
    consent_given: bool
    locale: str
    campaign_name: str | None = None


class ChannelChange(Schema):
    action: Literal["unsubscribe", "resubscribe"]
    channel: Literal["email", "sms"]


class UnsubscribeAll(Schema):
    action: Literal["unsubscribe_all"]


class Snooze(Schema):
    action: Literal["snooze"]
    months: Literal[3, 6, 12]


class GiveConsent(Schema):
    action: Literal["consent"]


class UpdateInfo(Schema):
    action: Literal["update_info"]
    headline: str | None = Field(default=None, max_length=300)
    city: str | None = Field(default=None, max_length=100)


PreferenceAction = ChannelChange | UnsubscribeAll | Snooze | GiveConsent | UpdateInfo


class PreferenceUpdateIn(RootModel[Annotated[PreferenceAction, Field(discriminator="action")]]):
    pass


class OtpRequestIn(Schema):
    kind: Literal["export", "delete"]


class OtpRequestOut(Schema):
    otp_id: str
    sent_to: str
    expires_in: int


class OtpVerifyIn(Schema):
    otp_id: Ref
    code: str = Field(min_length=4, max_length=8)
    kind: Literal["export", "delete"]


class DataRequestOut(Schema):
    request_id: str
    kind: str
    status: str
    due_at: datetime


class EmailLinkRequest(Schema):
    email: str = Field(min_length=3, max_length=200)


class PhoneLinkRequest(Schema):
    phone: str = Field(min_length=4, max_length=30)


class LinkRequestIn(RootModel[EmailLinkRequest | PhoneLinkRequest]):
    pass


class AckOut(Schema):
    message: str


class OneTapOut(Schema):
    recorded: str
    message: str
    locale: str
