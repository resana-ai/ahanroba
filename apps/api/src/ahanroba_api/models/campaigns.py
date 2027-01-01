from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    Boolean,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from ahanroba_api.db import Base, TenantMixin, TimestampMixin, VersionMixin


class Sender(Base, TenantMixin, TimestampMixin, VersionMixin):
    __tablename__ = "senders"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    type: Mapped[str] = mapped_column(String(20))
    name: Mapped[str] = mapped_column(String(200))
    address: Mapped[str | None] = mapped_column(String(200))
    connection_id: Mapped[str | None] = mapped_column(String(64))
    owner_id: Mapped[str | None] = mapped_column(String(64))
    org_level: Mapped[bool] = mapped_column(Boolean, default=False)
    daily_cap: Mapped[int] = mapped_column(Integer, default=50)
    warmup_stage: Mapped[int] = mapped_column(Integer, default=0)
    health: Mapped[str] = mapped_column(String(20), default="ok")
    unsub_rate_7d: Mapped[float] = mapped_column(Float, default=0.0)
    complaint_rate_7d: Mapped[float] = mapped_column(Float, default=0.0)
    bounce_rate_7d: Mapped[float] = mapped_column(Float, default=0.0)
    sent_7d: Mapped[int] = mapped_column(Integer, default=0)
    health_checked_at: Mapped[datetime | None]


class MessageTemplate(Base, TenantMixin, TimestampMixin, VersionMixin):
    __tablename__ = "message_templates"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    kind: Mapped[str] = mapped_column(String(30))
    channel: Mapped[str] = mapped_column(String(20))
    locale: Mapped[str] = mapped_column(String(5), default="en")
    subject: Mapped[str | None] = mapped_column(String(300))
    body: Mapped[str] = mapped_column(Text)
    variables: Mapped[list[str]] = mapped_column(ARRAY(String), default=list)
    required_blocks: Mapped[list[str]] = mapped_column(ARRAY(String), default=list)
    lint_status: Mapped[str] = mapped_column(String(20), default="unchecked")
    lint_report: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    created_by: Mapped[str | None] = mapped_column(String(64))


class Campaign(Base, TenantMixin, TimestampMixin, VersionMixin):
    __tablename__ = "campaigns"
    __table_args__ = (Index("ix_campaigns_tenant_status", "tenant_id", "status"),)

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    goal: Mapped[str] = mapped_column(String(20))
    role_title: Mapped[str | None] = mapped_column(String(200))
    audience_ref: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    sender_id: Mapped[str | None] = mapped_column(String(40))
    status: Mapped[str] = mapped_column(String(20), default="draft")
    pause_reason: Mapped[str | None] = mapped_column(String(30))
    approval_ref: Mapped[str | None] = mapped_column(String(64))
    core_sequence_id: Mapped[str | None] = mapped_column(String(64))
    owner_id: Mapped[str] = mapped_column(String(64))
    locale: Mapped[str] = mapped_column(String(5), default="en")
    note_for_approver: Mapped[str | None] = mapped_column(String(200))
    launch_summary: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    personalization_overrides: Mapped[dict[str, str]] = mapped_column(JSONB, default=dict)
    launched_at: Mapped[datetime | None]
    completed_at: Mapped[datetime | None]
    mission_id: Mapped[str | None] = mapped_column(String(40))


class CampaignStep(Base, TenantMixin):
    __tablename__ = "campaign_steps"
    __table_args__ = (UniqueConstraint("campaign_id", "order"),)

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    campaign_id: Mapped[str] = mapped_column(
        ForeignKey("campaigns.id", ondelete="CASCADE", deferrable=True, initially="DEFERRED"),
        index=True,
    )
    order: Mapped[int] = mapped_column(Integer)
    channel: Mapped[str] = mapped_column(String(20))
    delay_days: Mapped[int] = mapped_column(Integer, default=0)
    template_id: Mapped[str | None] = mapped_column(String(40))
    subject: Mapped[str | None] = mapped_column(String(300))
    body: Mapped[str] = mapped_column(Text)
    personalization: Mapped[bool] = mapped_column(Boolean, default=True)


class Enrollment(Base, TenantMixin):
    __tablename__ = "enrollments"
    __table_args__ = (
        UniqueConstraint("campaign_id", "talent_id"),
        Index("ix_enrollments_tenant_talent_at", "tenant_id", "talent_id", "enrolled_at"),
    )

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    campaign_id: Mapped[str] = mapped_column(
        ForeignKey("campaigns.id", ondelete="CASCADE", deferrable=True, initially="DEFERRED"),
        index=True,
    )
    talent_id: Mapped[str] = mapped_column(
        ForeignKey("talent_records.id", ondelete="CASCADE", deferrable=True, initially="DEFERRED"),
        index=True,
    )
    state: Mapped[str] = mapped_column(String(20), default="queued")
    channel: Mapped[str] = mapped_column(String(20))
    personal_line: Mapped[str | None] = mapped_column(Text)
    personalized_preview: Mapped[str | None] = mapped_column(Text)
    personal_line_source: Mapped[str | None] = mapped_column(String(20))
    last_step: Mapped[int] = mapped_column(Integer, default=0)
    core_enrollment_id: Mapped[str | None] = mapped_column(String(64))
    stopped_reason: Mapped[str | None] = mapped_column(String(60))
    next_step_at: Mapped[datetime | None]
    enrolled_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())


class OutboundMessage(Base, TenantMixin):
    __tablename__ = "outbound_messages"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    campaign_id: Mapped[str | None] = mapped_column(String(40), index=True)
    enrollment_id: Mapped[str | None] = mapped_column(String(40), index=True)
    talent_id: Mapped[str | None] = mapped_column(String(40), index=True)
    sender_id: Mapped[str | None] = mapped_column(String(40))
    step: Mapped[int | None] = mapped_column(Integer)
    channel: Mapped[str] = mapped_column(String(20))
    kind: Mapped[str] = mapped_column(String(30), default="campaign")
    status: Mapped[str] = mapped_column(String(20))
    sent_by: Mapped[str | None] = mapped_column(String(64))
    at: Mapped[datetime] = mapped_column(server_default=func.now())


class Reply(Base, TenantMixin):
    __tablename__ = "replies"
    __table_args__ = (Index("ix_replies_tenant_class", "tenant_id", "class"),)

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    core_message_id: Mapped[str | None] = mapped_column(String(64), unique=True)
    enrollment_id: Mapped[str | None] = mapped_column(String(40), index=True)
    campaign_id: Mapped[str | None] = mapped_column(String(40), index=True)
    talent_id: Mapped[str] = mapped_column(
        ForeignKey("talent_records.id", ondelete="CASCADE", deferrable=True, initially="DEFERRED"),
        index=True,
    )
    channel: Mapped[str] = mapped_column(String(20))
    class_: Mapped[str] = mapped_column("class", String(20))
    confidence: Mapped[float] = mapped_column(Float)
    classifier_source: Mapped[str] = mapped_column(String(20), default="model")
    needs_review: Mapped[bool] = mapped_column(Boolean, default=False)
    human_override: Mapped[str | None] = mapped_column(String(20))
    snooze_until: Mapped[datetime | None]
    confirmed_return_date: Mapped[date | None]
    body: Mapped[str | None] = mapped_column(Text)
    assignee_id: Mapped[str | None] = mapped_column(String(64))
    handled: Mapped[bool] = mapped_column(Boolean, default=False)
    received_at: Mapped[datetime] = mapped_column(server_default=func.now())
