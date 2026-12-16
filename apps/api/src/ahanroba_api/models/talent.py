from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    Boolean,
    Date,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from ahanroba_api.db import Base, TenantMixin, TimestampMixin, VersionMixin


class TalentRecord(Base, TenantMixin, TimestampMixin, VersionMixin):
    __tablename__ = "talent_records"
    __table_args__ = (
        Index("ix_talent_records_tenant_status", "tenant_id", "status"),
        Index("ix_talent_records_tenant_name_key", "tenant_id", "name_key"),
        Index(
            "ix_talent_records_kadr",
            "tenant_id",
            "kadr_checked_at",
            postgresql_where=text("kadr_candidate_ref IS NOT NULL"),
        ),
    )

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    name_fa: Mapped[str | None] = mapped_column(String(200))
    name_en: Mapped[str | None] = mapped_column(String(200))
    name_key: Mapped[str | None] = mapped_column(String(200))
    headline: Mapped[str | None] = mapped_column(String(300))
    location: Mapped[str | None] = mapped_column(String(100))
    remote_ok: Mapped[bool | None] = mapped_column(Boolean)
    experience_years: Mapped[int | None] = mapped_column(Integer)
    skills: Mapped[list[str]] = mapped_column(ARRAY(String), default=list, server_default="{}")
    industries: Mapped[list[str]] = mapped_column(ARRAY(String), default=list, server_default="{}")
    companies: Mapped[list[str]] = mapped_column(ARRAY(String), default=list, server_default="{}")
    experiences: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB, default=list, server_default="[]"
    )
    education: Mapped[list[str]] = mapped_column(JSONB, default=list, server_default="[]")
    links: Mapped[list[str]] = mapped_column(JSONB, default=list, server_default="[]")
    summary: Mapped[str | None] = mapped_column(Text)
    resume_text: Mapped[str | None] = mapped_column(Text)
    resume_file_key: Mapped[str | None] = mapped_column(String(300))
    resume_date: Mapped[date | None] = mapped_column(Date)
    resume_version: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    extraction_ref: Mapped[str | None] = mapped_column(String(64))
    resana_profile_ref: Mapped[str | None] = mapped_column(String(64), index=True)
    kadr_candidate_ref: Mapped[str | None] = mapped_column(String(64))
    kadr_status: Mapped[str | None] = mapped_column(String(20))
    kadr_job_title: Mapped[str | None] = mapped_column(String(200))
    kadr_status_at: Mapped[datetime | None]
    kadr_checked_at: Mapped[datetime | None]
    status: Mapped[str] = mapped_column(String(20), default="active", server_default="active")
    primary_source: Mapped[str] = mapped_column(String(30))
    primary_basis: Mapped[str] = mapped_column(String(30))
    last_interaction_at: Mapped[datetime | None]
    retention_until: Mapped[datetime | None]
    snooze_until: Mapped[datetime | None]
    merged_into: Mapped[str | None] = mapped_column(String(40))
    owner_id: Mapped[str | None] = mapped_column(String(64))
    created_by_batch: Mapped[str | None] = mapped_column(String(40), index=True)
    last_campaign_at: Mapped[datetime | None]
    field_provenance: Mapped[dict[str, str]] = mapped_column(
        JSONB, default=dict, server_default="{}"
    )
    field_confidence: Mapped[dict[str, float]] = mapped_column(
        JSONB, default=dict, server_default="{}"
    )

    @property
    def display_name(self) -> str | None:
        return self.name_for("en")

    def name_for(self, locale: str) -> str | None:
        return (self.name_fa or self.name_en) if locale == "fa" else (self.name_en or self.name_fa)


class TalentVersion(Base, TenantMixin):
    __tablename__ = "talent_versions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    talent_id: Mapped[str] = mapped_column(
        ForeignKey("talent_records.id", ondelete="CASCADE", deferrable=True, initially="DEFERRED"),
        index=True,
    )
    resume_version: Mapped[int] = mapped_column(Integer)
    resume_date: Mapped[date | None] = mapped_column(Date)
    snapshot: Mapped[dict[str, Any]] = mapped_column(JSONB)
    batch_id: Mapped[str | None] = mapped_column(String(40))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class ContactPoint(Base, TenantMixin):
    __tablename__ = "contact_points"
    __table_args__ = (UniqueConstraint("tenant_id", "type", "value_hash"),)

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    talent_id: Mapped[str] = mapped_column(
        ForeignKey("talent_records.id", ondelete="CASCADE", deferrable=True, initially="DEFERRED"),
        index=True,
    )
    type: Mapped[str] = mapped_column(String(20))
    value_encrypted: Mapped[str] = mapped_column(Text)
    value_hash: Mapped[str] = mapped_column(String(64), index=True)
    masked: Mapped[str] = mapped_column(String(64))
    verified: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    bounced: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    provenance_id: Mapped[str | None] = mapped_column(String(40))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class Provenance(Base, TenantMixin):
    __tablename__ = "provenances"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    talent_id: Mapped[str] = mapped_column(
        ForeignKey("talent_records.id", ondelete="CASCADE", deferrable=True, initially="DEFERRED"),
        index=True,
    )
    source_type: Mapped[str] = mapped_column(String(30))
    batch_id: Mapped[str | None] = mapped_column(String(40), index=True)
    collected_at: Mapped[datetime | None]
    lawful_basis: Mapped[str] = mapped_column(String(30))
    notice_given: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    evidence_ref: Mapped[str | None] = mapped_column(String(300))
    description: Mapped[str | None] = mapped_column(String(500))
    fields: Mapped[list[str]] = mapped_column(ARRAY(String), default=list, server_default="{}")
    consent_valid_until: Mapped[datetime | None]
    superseded_by: Mapped[str | None] = mapped_column(String(40))
    created_by: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class Contactability(Base, TenantMixin):
    __tablename__ = "contactability"

    talent_id: Mapped[str] = mapped_column(
        ForeignKey("talent_records.id", ondelete="CASCADE", deferrable=True, initially="DEFERRED"),
        primary_key=True,
    )
    channel: Mapped[str] = mapped_column(String(20), primary_key=True)
    state: Mapped[str] = mapped_column(String(30))
    reason: Mapped[str] = mapped_column(String(60))
    computed_at: Mapped[datetime] = mapped_column(server_default=func.now())


class ContactPreference(Base, TenantMixin):
    __tablename__ = "contact_preferences"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    talent_id: Mapped[str] = mapped_column(
        ForeignKey("talent_records.id", ondelete="CASCADE", deferrable=True, initially="DEFERRED"),
        index=True,
    )
    channel: Mapped[str | None] = mapped_column(String(20))
    state: Mapped[str] = mapped_column(String(20))
    until: Mapped[datetime | None]
    source: Mapped[str] = mapped_column(String(30))
    at: Mapped[datetime] = mapped_column(server_default=func.now())


class PreferenceToken(Base, TenantMixin):
    __tablename__ = "preference_tokens"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    talent_id: Mapped[str] = mapped_column(
        ForeignKey("talent_records.id", ondelete="CASCADE", deferrable=True, initially="DEFERRED"),
        index=True,
    )
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    campaign_id: Mapped[str | None] = mapped_column(String(40))
    enrollment_id: Mapped[str | None] = mapped_column(String(40))
    channel: Mapped[str | None] = mapped_column(String(20))
    purpose: Mapped[str] = mapped_column(String(30), default="preferences")
    expires_at: Mapped[datetime]
    used_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class Tag(Base, TenantMixin):
    __tablename__ = "tags"
    __table_args__ = (UniqueConstraint("tenant_id", "name"),)

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    name: Mapped[str] = mapped_column(String(80))
    color: Mapped[str] = mapped_column(String(20), default="sky")
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class TalentTag(Base, TenantMixin):
    __tablename__ = "talent_tags"

    talent_id: Mapped[str] = mapped_column(
        ForeignKey("talent_records.id", ondelete="CASCADE", deferrable=True, initially="DEFERRED"),
        primary_key=True,
    )
    tag_id: Mapped[str] = mapped_column(
        ForeignKey("tags.id", ondelete="CASCADE", deferrable=True, initially="DEFERRED"),
        primary_key=True,
    )
    added_by: Mapped[str | None] = mapped_column(String(64))
    added_at: Mapped[datetime] = mapped_column(server_default=func.now())


class Note(Base, TenantMixin, TimestampMixin):
    __tablename__ = "notes"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    talent_id: Mapped[str] = mapped_column(
        ForeignKey("talent_records.id", ondelete="CASCADE", deferrable=True, initially="DEFERRED"),
        index=True,
    )
    author_id: Mapped[str] = mapped_column(String(64))
    body: Mapped[str] = mapped_column(Text)
    visibility: Mapped[str] = mapped_column(String(20), default="team")


class TimelineEvent(Base, TenantMixin):
    __tablename__ = "timeline_events"
    __table_args__ = (Index("ix_timeline_talent_at", "talent_id", "at"),)

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    talent_id: Mapped[str] = mapped_column(
        ForeignKey("talent_records.id", ondelete="CASCADE", deferrable=True, initially="DEFERRED")
    )
    kind: Mapped[str] = mapped_column(String(30))
    ref: Mapped[str | None] = mapped_column(String(80))
    summary: Mapped[str | None] = mapped_column(String(1000))
    meta: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, server_default="{}")
    actor_id: Mapped[str | None] = mapped_column(String(64))
    at: Mapped[datetime] = mapped_column(server_default=func.now())


class MergeSuggestion(Base, TenantMixin):
    __tablename__ = "merge_suggestions"
    __table_args__ = (UniqueConstraint("tenant_id", "a", "b"),)

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    a: Mapped[str] = mapped_column(String(40), index=True)
    b: Mapped[str] = mapped_column(String(40), index=True)
    signals: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    score: Mapped[float] = mapped_column(Float)
    status: Mapped[str] = mapped_column(String(20), default="pending")
    decided_by: Mapped[str | None] = mapped_column(String(64))
    decided_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class MergeHistory(Base, TenantMixin):
    __tablename__ = "merge_history"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    survivor_id: Mapped[str] = mapped_column(String(40), index=True)
    merged_id: Mapped[str] = mapped_column(String(40), index=True)
    survivor_snapshot: Mapped[dict[str, Any]] = mapped_column(JSONB)
    merged_snapshot: Mapped[dict[str, Any]] = mapped_column(JSONB)
    moved: Mapped[dict[str, list[str]]] = mapped_column(JSONB, default=dict)
    merged_by: Mapped[str | None] = mapped_column(String(64))
    merged_at: Mapped[datetime] = mapped_column(server_default=func.now())
    unmerged_at: Mapped[datetime | None]
