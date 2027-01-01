from typing import Any, Literal

from pydantic import BaseModel, Field


class Tenant(BaseModel):
    tenant_id: str


class BatchPatch(Tenant):
    status: Literal["mapping", "processing", "ready_to_commit", "committed", "failed"] | None = None
    progress: dict[str, Any] | None = None
    stats: dict[str, int] | None = None
    mapping_proposal: dict[str, Any] | None = None
    preview_rows: list[list[Any]] | None = None
    errors_file_key: str | None = None
    error_summary: list[dict[str, Any]] | None = None
    dropped_columns: list[str] | None = None
    file_status: dict[str, str] | None = None


class MatchKeysIn(Tenant):
    contacts: list[dict[str, str]] = Field(default_factory=list, max_length=5000)
    name_keys: list[str] = Field(default_factory=list, max_length=5000)


class ChunkIn(Tenant):
    records: list[dict[str, Any]] = Field(max_length=500)


class FinalizeIn(Tenant):
    stats: dict[str, int] = Field(default_factory=dict)


class DocsIn(Tenant):
    ids: list[str] = Field(max_length=1000)


class MissionPatch(Tenant):
    expected_version: int | None = Field(default=None, ge=1, strict=True)
    retry_version: int | None = Field(default=None, ge=1, strict=True)
    retry_reason: str | None = Field(default=None, min_length=1, max_length=80)
    status: Literal["brief_pending", "running", "paused"] | None = None
    status_reason: str | None = None
    brief_preview: dict[str, Any] | None = None
    progress: dict[str, Any] | None = None
    ai_cost: int | None = None
    agent_run_ref: str | None = None


class ShortlistIn(Tenant):
    items: list[dict[str, Any]] = Field(max_length=200)


class MissionFinalizeIn(Tenant):
    status: Literal["shortlist_ready", "budget_exhausted"]
    reason: str | None = None


class ScreenIn(Tenant):
    ids: list[str] = Field(max_length=500)
    off_limits_extra: list[str] = Field(default_factory=list)


class AlertRunIn(Tenant):
    saved_search_id: str
    count: int = Field(ge=0)
    revision: str | None = None
