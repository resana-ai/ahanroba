import json
from collections.abc import Iterable, Sequence
from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ahanroba_api.container import Services
from ahanroba_api.db import actor_meta, one_at_a_time
from ahanroba_api.domain import texts
from ahanroba_api.domain.enums import INTERACTION_KINDS, TimelineKind
from ahanroba_api.domain.org_settings import OrgSettings, UserSettings
from ahanroba_api.domain.records import RetentionPolicy
from ahanroba_api.domain.texts import notification_text
from ahanroba_api.models import (
    AuditEntry,
    NetworkContactRequest,
    Notification,
    OrgSettingsRow,
    OutboxEvent,
    OutreachSuspension,
    TalentRecord,
    TimelineEvent,
    UserSettingsRow,
)
from ahanroba_common.errors import Problem
from ahanroba_common.events import PUBLIC_EVENTS, SOURCE_API, Topics, make_event
from ahanroba_common.ids import new_id
from ahanroba_common.platform import CoreError, CoreUnavailable


def now() -> datetime:
    return datetime.now(UTC)


async def require_outreach_allowed(session: AsyncSession, tenant_id: str) -> None:
    active = await session.scalar(
        select(func.count())
        .select_from(OutreachSuspension)
        .where(OutreachSuspension.tenant_id == tenant_id, OutreachSuspension.lifted_at.is_(None))
    )
    if active:
        raise Problem(423, "outreach-suspended")


def emit(
    session: AsyncSession,
    type_: str,
    data: BaseModel | dict[str, Any],
    *,
    tenant_id: str | None,
    key: str,
    topic: str | None = None,
) -> None:
    resolved_topic = topic or PUBLIC_EVENTS[type_][0]
    event = make_event(type_, data, source=SOURCE_API, subject=key, tenant_id=tenant_id)
    session.add(
        OutboxEvent(
            id=event.id,
            tenant_id=tenant_id,
            topic=resolved_topic,
            key=key,
            type=type_,
            payload=event.to_bytes(),
        )
    )


def emit_index(
    session: AsyncSession, tenant_id: str, talent_ids: Iterable[str], op: str = "upsert"
) -> None:
    ids = sorted(set(talent_ids))
    for start in range(0, len(ids), 200):
        chunk = ids[start : start + 200]
        emit(
            session,
            "ahanroba.index.requested",
            {"tenant_id": tenant_id, "talent_ids": chunk, "op": op},
            tenant_id=tenant_id,
            key=chunk[0],
            topic=Topics.INT_INDEX,
        )


def audit(
    session: AsyncSession,
    tenant_id: str,
    actor_id: str | None,
    action: str,
    target: str | None = None,
    **meta: Any,
) -> None:
    session.add(
        AuditEntry(
            id=new_id("aud"),
            tenant_id=tenant_id,
            actor_id=actor_id,
            action=action,
            target=target,
            meta={**actor_meta(session), **meta},
        )
    )


async def add_timeline(
    session: AsyncSession,
    tenant_id: str,
    talent_id: str,
    kind: TimelineKind,
    *,
    summary: str | None = None,
    ref: str | None = None,
    actor_id: str | None = None,
    meta: dict[str, Any] | None = None,
    at: datetime | None = None,
    retention: RetentionPolicy | None = None,
) -> TimelineEvent:
    event = TimelineEvent(
        id=new_id("tle"),
        tenant_id=tenant_id,
        talent_id=talent_id,
        kind=str(kind),
        summary=summary,
        ref=ref,
        actor_id=actor_id,
        meta=meta or {},
        at=at or now(),
    )
    session.add(event)
    if kind in INTERACTION_KINDS:
        record = await session.get(TalentRecord, talent_id)
        if record is not None and (
            record.last_interaction_at is None or event.at > record.last_interaction_at
        ):
            record.last_interaction_at = event.at
            record.retention_until = (retention or RetentionPolicy()).retention_until(event.at)
    return event


def notify(
    session: AsyncSession,
    tenant_id: str,
    user_ids: Sequence[str],
    kind: str,
    *,
    key: str | None = None,
    params: dict[str, Any] | None = None,
    link: str | None = None,
) -> None:
    recipients = list(dict.fromkeys(u for u in user_ids if u))
    if not recipients:
        return
    message = {"key": key or kind, "params": params or {}}
    title, body = notification_text(message, "en")
    for uid in recipients:
        session.add(
            Notification(
                id=new_id("ntf"),
                tenant_id=tenant_id,
                user_id=uid,
                kind=kind,
                title=title[:300],
                body=body[:1000] if body else None,
                message=message,
                link=link,
            )
        )
    emit(
        session,
        "ahanroba.notification.requested",
        {
            "notification_id": new_id("ntf"),
            "user_ids": recipients,
            "kind": kind,
            "message": message,
            "link": link,
        },
        tenant_id=tenant_id,
        key=recipients[0],
        topic=Topics.INT_NOTIFICATIONS,
    )


async def org_settings(session: AsyncSession, tenant_id: str) -> tuple[OrgSettings, int]:
    row = await session.scalar(select(OrgSettingsRow).where(OrgSettingsRow.tenant_id == tenant_id))
    if row is None:
        return OrgSettings(), 1
    return OrgSettings.model_validate(row.settings), row.version


async def org_locale(session: AsyncSession, tenant_id: str) -> str:
    settings, _ = await org_settings(session, tenant_id)
    return settings.locale


async def org_text(session: AsyncSession, tenant_id: str, key: str, **params: Any) -> str:
    return texts.text(key, await org_locale(session, tenant_id), **params)


async def user_settings(
    session: AsyncSession, tenant_id: str, user_id: str
) -> tuple[UserSettings, int]:
    row = await session.scalar(
        select(UserSettingsRow).where(
            UserSettingsRow.tenant_id == tenant_id, UserSettingsRow.user_id == user_id
        )
    )
    if row is None:
        return UserSettings(), 1
    return UserSettings.model_validate(row.settings), row.version


async def retention_policy(session: AsyncSession, tenant_id: str) -> RetentionPolicy:
    settings, _ = await org_settings(session, tenant_id)
    return RetentionPolicy(settings.retention_months, settings.re_permission_lead_days)


async def org_members(services: Services, org_id: str) -> list[dict[str, Any]]:
    cache_key = f"members:{org_id}"
    cached = await services.redis.get(cache_key)
    if cached:
        loaded: list[dict[str, Any]] = json.loads(cached)
        return loaded
    try:
        members = await services.platform.org_members(org_id)
    except CoreUnavailable:
        return []
    await services.redis.set(cache_key, json.dumps(members, ensure_ascii=False), ex=120)
    return members


async def require_member(services: Services, org_id: str, user_id: str) -> None:
    members = await org_members(services, org_id)
    if not members:
        raise Problem(503, "core-unavailable")
    if user_id not in {m["user_id"] for m in members}:
        raise Problem(404, "not-found", detail="member not found")


async def admin_ids(services: Services, org_id: str) -> list[str]:
    return [
        m["user_id"]
        for m in await org_members(services, org_id)
        if m.get("role") in {"owner", "admin"}
    ]


async def owner_ids(services: Services, org_id: str) -> list[str]:
    return [m["user_id"] for m in await org_members(services, org_id) if m.get("role") == "owner"]


USAGE_DEFAULTS = {
    "ahanroba:network_views_per_month": 200,
    "ahanroba:network_requests_per_month": 50,
    "ahanroba:campaign_emails_per_month": 2000,
    "ahanroba:active_campaigns": 5,
    "ahanroba:missions_per_month": 5,
    "ahanroba:saved_search_alerts": 20,
}


def _bundled_defaults(services: Services, result: dict[str, Any]) -> bool:
    settings = getattr(services, "settings", None)
    return (
        settings is not None
        and settings.env in {"dev", "test"}
        and not settings.shared_core_url
        and not settings.ecosystem_mcp_url
        and not settings.kadr_api_url
        and not any(key in result for key in ("product", "status", "plan_id", "current_period_end"))
    )


async def entitlements(services: Services, org_id: str) -> dict[str, Any]:
    """Read the current contract on each decision, including immediately after payment or expiry."""
    shared_access = bool(getattr(getattr(services, "settings", None), "shared_core_url", None))
    unavailable: dict[str, Any] = {
        "self_service": shared_access,
        "plan": None,
        "seats": None,
        "entitlements": {},
        "plan_unavailable": True,
    }
    try:
        result = await services.platform.entitlements(org_id)
    except CoreUnavailable:
        return unavailable
    except CoreError as exc:
        if exc.status >= 500:
            return unavailable
        if exc.status != 404:
            raise
        result = {"plan": None, "seats": 1, "entitlements": {}}
    if (
        not isinstance(result, dict)
        or result.get("org_id", org_id) != org_id
        or result.get("product", "ahanroba") != "ahanroba"
        or not isinstance(result.get("entitlements"), dict)
    ):
        return unavailable
    bundled = _bundled_defaults(services, result)
    shared_access = shared_access or result.get("product") == "ahanroba" or "status" in result
    end = result.get("current_period_end")
    expired = False
    if end is not None:
        try:
            expiry = datetime.fromisoformat(str(end))
            if expiry.tzinfo is None:
                return unavailable
            expired = expiry <= now()
        except ValueError:
            return unavailable
    enabled = result.get("status", "active") in ("active", "trialing", "trial")
    if not bundled and (not result.get("plan") or expired or not enabled):
        return {
            "self_service": shared_access,
            "plan": None,
            "seats": 0,
            "entitlements": {},
            "inactive": True,
        }
    return {
        **result,
        "self_service": shared_access,
        "plan": result.get("plan_id") or result.get("plan"),
        "bundled_defaults": bundled,
    }


def configured_limit(ent: dict[str, Any], key: str) -> int | None:
    if ent.get("plan_unavailable"):
        return None
    value = ent.get("entitlements", {}).get(key)
    if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
        return value
    return None if ent.get("bundled_defaults") else 0


async def entitlement(services: Services, org_id: str, key: str, default: int | None = None) -> int:
    contract = await entitlements(services, org_id)
    if contract.get("plan_unavailable"):
        raise Problem(503, "core-unavailable", detail="Could not verify the plan. Try again.")
    value = configured_limit(contract, key)
    if value is not None:
        return value
    return USAGE_DEFAULTS[key] if default is None else default


async def record_capacity(services: Services, session: AsyncSession, org_id: str) -> int:
    """Reserve the tenant's count for this transaction, once per manual record or import chunk."""
    await one_at_a_time(session, f"ahanroba-records:{org_id}")
    limit = await entitlement(services, org_id, "ahanroba:records", 20000)
    used = await session.scalar(
        select(func.count())
        .select_from(TalentRecord)
        .where(TalentRecord.tenant_id == org_id, TalentRecord.merged_into.is_(None))
    )
    return max(0, limit - int(used or 0) - await pending_records(session, org_id))


async def pending_records(session: AsyncSession, org_id: str) -> int:
    """A pending consent request promises room for its record when consent arrives."""
    held = await session.scalar(
        select(func.count())
        .select_from(NetworkContactRequest)
        .where(
            NetworkContactRequest.tenant_id == org_id,
            NetworkContactRequest.status == "pending",
            ~select(TalentRecord.id)
            .where(
                TalentRecord.tenant_id == org_id,
                TalentRecord.resana_profile_ref == NetworkContactRequest.resana_profile_id,
            )
            .exists(),
        )
    )
    return int(held or 0)


async def require_record_capacity(services: Services, session: AsyncSession, org_id: str) -> None:
    if not await record_capacity(services, session, org_id):
        raise Problem(402, "quota-exceeded", detail="The workspace has reached its record limit.")
