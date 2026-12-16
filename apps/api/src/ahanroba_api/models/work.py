from datetime import datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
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


class ImportBatch(Base, TenantMixin, TimestampMixin, VersionMixin):
    __tablename__ = "import_batches"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    created_by: Mapped[str] = mapped_column(String(64))
    name: Mapped[str | None] = mapped_column(String(200))
    status: Mapped[str] = mapped_column(String(20), index=True)
    source_type: Mapped[str] = mapped_column(String(30))
    declared_basis: Mapped[dict[str, Any]] = mapped_column(JSONB)
    attestation: Mapped[dict[str, Any]] = mapped_column(JSONB)
    mapping: Mapped[dict[str, str] | None] = mapped_column(JSONB)
    mapping_proposal: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    preview_rows: Mapped[list[list[Any]] | None] = mapped_column(JSONB)
    dropped_columns: Mapped[list[str]] = mapped_column(
        ARRAY(String), default=list, server_default="{}"
    )
    stats: Mapped[dict[str, int]] = mapped_column(JSONB, default=dict, server_default="{}")
    progress: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, server_default="{}")
    errors_file_key: Mapped[str | None] = mapped_column(String(300))
    error_summary: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB, default=list, server_default="[]"
    )
    committed_at: Mapped[datetime | None]
    cancelled_at: Mapped[datetime | None]
    reverted_at: Mapped[datetime | None]


class ImportFile(Base, TenantMixin):
    __tablename__ = "import_files"
    __table_args__ = (UniqueConstraint("batch_id", "file_sha256"),)

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    batch_id: Mapped[str] = mapped_column(
        ForeignKey("import_batches.id", ondelete="CASCADE", deferrable=True, initially="DEFERRED"),
        index=True,
    )
    filename: Mapped[str] = mapped_column(String(300))
    kind: Mapped[str] = mapped_column(String(20))
    size: Mapped[int] = mapped_column(BigInteger)
    content_type: Mapped[str | None] = mapped_column(String(120))
    file_sha256: Mapped[str] = mapped_column(String(64))
    s3_key: Mapped[str] = mapped_column(String(300))
    upload_id: Mapped[str | None] = mapped_column(String(300))
    part_count: Mapped[int] = mapped_column(Integer, default=1)
    status: Mapped[str] = mapped_column(String(20), default="pending")
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class ImportChunk(Base, TenantMixin):
    __tablename__ = "import_chunks"

    batch_id: Mapped[str] = mapped_column(
        ForeignKey("import_batches.id", ondelete="CASCADE", deferrable=True, initially="DEFERRED"),
        primary_key=True,
    )
    chunk_no: Mapped[int] = mapped_column(Integer, primary_key=True)
    result: Mapped[dict[str, Any]] = mapped_column(JSONB)
    committed_at: Mapped[datetime] = mapped_column(server_default=func.now())


class Pool(Base, TenantMixin, TimestampMixin, VersionMixin):
    __tablename__ = "pools"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str | None] = mapped_column(String(1000))
    owner_id: Mapped[str] = mapped_column(String(64))
    visibility: Mapped[str] = mapped_column(String(20), default="private")
    shared_with_hiring_managers: Mapped[bool] = mapped_column(Boolean, default=False)
    mission_id: Mapped[str | None] = mapped_column(String(40))


class PoolMembership(Base, TenantMixin):
    __tablename__ = "pool_memberships"
    __table_args__ = (
        UniqueConstraint("pool_id", "talent_ref"),
        Index("ix_pool_memberships_pool_stage", "pool_id", "stage"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    pool_id: Mapped[str] = mapped_column(
        ForeignKey("pools.id", ondelete="CASCADE", deferrable=True, initially="DEFERRED"),
        index=True,
    )
    talent_ref: Mapped[str] = mapped_column(String(80), index=True)
    added_by: Mapped[str | None] = mapped_column(String(64))
    source: Mapped[str] = mapped_column(String(20), default="manual")
    note: Mapped[str | None] = mapped_column(String(500))
    snapshot: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    added_at: Mapped[datetime] = mapped_column(server_default=func.now())
    stage: Mapped[str] = mapped_column(String(20), default="new", server_default="new")
    stage_changed_at: Mapped[datetime | None]
    stage_changed_by: Mapped[str | None] = mapped_column(String(64))
    stage_reason: Mapped[str | None] = mapped_column(String(40))


class PoolStageChange(Base, TenantMixin):
    """Every move between engagement stages, kept for the pool funnel report."""

    __tablename__ = "pool_stage_changes"
    __table_args__ = (Index("ix_pool_stage_changes_pool_at", "pool_id", "at"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    pool_id: Mapped[str] = mapped_column(
        ForeignKey("pools.id", ondelete="CASCADE", deferrable=True, initially="DEFERRED")
    )
    talent_ref: Mapped[str] = mapped_column(String(80), index=True)
    from_stage: Mapped[str] = mapped_column(String(20))
    to_stage: Mapped[str] = mapped_column(String(20))
    reason: Mapped[str] = mapped_column(String(40))
    changed_by: Mapped[str | None] = mapped_column(String(64))
    at: Mapped[datetime] = mapped_column(server_default=func.now())


class SavedSearch(Base, TenantMixin, TimestampMixin):
    __tablename__ = "saved_searches"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    owner_id: Mapped[str] = mapped_column(String(64), index=True)
    name: Mapped[str] = mapped_column(String(200))
    query_text: Mapped[str] = mapped_column(String(500))
    filters: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    scope: Mapped[str] = mapped_column(String(20), default="own")
    alert: Mapped[str] = mapped_column(String(20), default="none")
    last_alert_at: Mapped[datetime | None]
    last_alert_count: Mapped[int] = mapped_column(Integer, default=0)


class SavedView(Base, TenantMixin):
    __tablename__ = "saved_views"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    owner_id: Mapped[str] = mapped_column(String(64))
    name: Mapped[str] = mapped_column(String(200))
    page: Mapped[str] = mapped_column(String(40), default="talent")
    filters: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    columns: Mapped[list[str]] = mapped_column(ARRAY(String), default=list)
    shared: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class Task(Base, TenantMixin, TimestampMixin):
    __tablename__ = "tasks"
    __table_args__ = (
        Index("ix_tasks_tenant_assignee_status", "tenant_id", "assignee_id", "status"),
        Index(
            "ix_tasks_due_unreminded",
            "due_at",
            postgresql_where=text("status = 'open' AND reminded_at IS NULL AND due_at IS NOT NULL"),
        ),
    )

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    talent_id: Mapped[str | None] = mapped_column(
        ForeignKey("talent_records.id", ondelete="CASCADE", deferrable=True, initially="DEFERRED"),
        index=True,
    )
    assignee_id: Mapped[str] = mapped_column(String(64))
    kind: Mapped[str] = mapped_column(String(30))
    title: Mapped[str] = mapped_column(String(300))
    due_at: Mapped[datetime | None]
    status: Mapped[str] = mapped_column(String(20), default="open")
    created_by: Mapped[str | None] = mapped_column(String(64))
    source_ref: Mapped[str | None] = mapped_column(String(80))
    completed_at: Mapped[datetime | None]
    reminded_at: Mapped[datetime | None]


class OffLimitsEntry(Base, TenantMixin):
    __tablename__ = "off_limits"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    company_name: Mapped[str] = mapped_column(String(200))
    company_key: Mapped[str] = mapped_column(String(200), index=True)
    company_ref: Mapped[str | None] = mapped_column(String(64))
    reason: Mapped[str | None] = mapped_column(String(300))
    until: Mapped[datetime | None]
    created_by: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class NetworkContactRequest(Base, TenantMixin):
    __tablename__ = "network_contact_requests"
    __table_args__ = (
        Index(
            "uq_ncr_pending",
            "tenant_id",
            "resana_profile_id",
            unique=True,
            postgresql_where="status = 'pending'",
        ),
    )

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    resana_profile_id: Mapped[str] = mapped_column(String(64), index=True)
    requested_by: Mapped[str] = mapped_column(String(64))
    message: Mapped[str] = mapped_column(String(500))
    status: Mapped[str] = mapped_column(String(20), default="pending")
    conversation_ref: Mapped[str | None] = mapped_column(String(64))
    core_message_id: Mapped[str | None] = mapped_column(String(64))
    talent_id: Mapped[str | None] = mapped_column(String(40))
    decided_at: Mapped[datetime | None]
    expires_at: Mapped[datetime]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class NetworkView(Base, TenantMixin):
    __tablename__ = "network_views"
    __table_args__ = (Index("ix_network_views_user_at", "tenant_id", "user_id", "viewed_at"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(String(64))
    resana_profile_id: Mapped[str] = mapped_column(String(64))
    charged: Mapped[bool] = mapped_column(Boolean, default=True)
    viewed_at: Mapped[datetime] = mapped_column(server_default=func.now())


class SourcingMission(Base, TenantMixin, TimestampMixin, VersionMixin):
    __tablename__ = "sourcing_missions"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    created_by: Mapped[str] = mapped_column(String(64))
    title: Mapped[str] = mapped_column(String(200))
    brief: Mapped[str] = mapped_column(Text)
    must_have: Mapped[list[str]] = mapped_column(ARRAY(String), default=list)
    nice_to_have: Mapped[list[str]] = mapped_column(ARRAY(String), default=list)
    sources: Mapped[list[str]] = mapped_column(ARRAY(String), default=list)
    off_limits: Mapped[list[str]] = mapped_column(ARRAY(String), default=list)
    target_count: Mapped[int] = mapped_column(Integer, default=25)
    budget: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    agent_run_ref: Mapped[str | None] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(30), index=True)
    status_reason: Mapped[str | None] = mapped_column(String(300))
    progress: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    brief_preview: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    pool_id: Mapped[str | None] = mapped_column(String(40))
    approval_request_id: Mapped[str | None] = mapped_column(String(64))
    ai_cost: Mapped[int] = mapped_column(Integer, default=0)
    completed_at: Mapped[datetime | None]


class ShortlistItem(Base, TenantMixin):
    __tablename__ = "shortlist_items"
    __table_args__ = (UniqueConstraint("mission_id", "talent_ref"),)

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    mission_id: Mapped[str] = mapped_column(
        ForeignKey(
            "sourcing_missions.id", ondelete="CASCADE", deferrable=True, initially="DEFERRED"
        ),
        index=True,
    )
    talent_ref: Mapped[str | None] = mapped_column(String(80))
    source: Mapped[str] = mapped_column(String(20), default="own")
    rank: Mapped[int] = mapped_column(Integer)
    score: Mapped[float] = mapped_column(default=0.0)
    headline: Mapped[str | None] = mapped_column(String(300))
    reasons: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    gaps: Mapped[list[str]] = mapped_column(JSONB, default=list)
    evidence: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    contactability: Mapped[dict[str, str]] = mapped_column(JSONB, default=dict)
    freshness: Mapped[str | None] = mapped_column(String(100))
    draft_message: Mapped[str | None] = mapped_column(Text)
    edited_message: Mapped[str | None] = mapped_column(Text)
    decision: Mapped[str] = mapped_column(String(20), default="pending")
    decided_by: Mapped[str | None] = mapped_column(String(64))
    decided_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class MissionTemplate(Base, TenantMixin):
    __tablename__ = "mission_templates"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    brief: Mapped[str] = mapped_column(Text)
    must_have: Mapped[list[str]] = mapped_column(ARRAY(String), default=list)
    nice_to_have: Mapped[list[str]] = mapped_column(ARRAY(String), default=list)
    target_count: Mapped[int] = mapped_column(Integer, default=25)
    created_by: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class Notification(Base, TenantMixin):
    __tablename__ = "notifications"
    __table_args__ = (Index("ix_notifications_user", "tenant_id", "user_id", "read_at"),)

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    user_id: Mapped[str] = mapped_column(String(64))
    kind: Mapped[str] = mapped_column(String(40))
    title: Mapped[str] = mapped_column(String(300))
    body: Mapped[str | None] = mapped_column(String(1000))
    link: Mapped[str | None] = mapped_column(String(300))
    message: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    read_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
