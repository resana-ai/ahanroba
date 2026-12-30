import json
from typing import Any

import structlog
from sqlalchemy import select, text, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from ahanroba_api.campaigns import lifecycle, replies
from ahanroba_api.container import Services
from ahanroba_api.db import set_tenant
from ahanroba_api.domain import texts
from ahanroba_api.domain.enums import (
    DsrKind,
    LawfulBasis,
    PreferenceSource,
    RequestStatus,
    SourceType,
    TimelineKind,
)
from ahanroba_api.domain.org_settings import topic_of
from ahanroba_api.domain.texts import notification_text
from ahanroba_api.events.outbox import ANSWERS
from ahanroba_api.events.privacy_request import bundled_request, includes_ahanroba
from ahanroba_api.events.privacy_request import request_id as privacy_request_id
from ahanroba_api.models import (
    ContactPoint,
    ExportJob,
    NetworkContactRequest,
    OutboxEvent,
    PoolMembership,
    ProcessedEvent,
    Provenance,
    ShortlistItem,
    TalentRecord,
)
from ahanroba_api.services import compliance, missions, webhooks
from ahanroba_api.services import contactability as cty
from ahanroba_api.services.admin import run_export
from ahanroba_api.services.core import (
    add_timeline,
    emit_index,
    notify,
    now,
    org_locale,
    retention_policy,
    user_settings,
)
from ahanroba_api.services.talent import normalize_contact
from ahanroba_common.crypto import contact_hash
from ahanroba_common.events import PUBLIC_EVENTS, CloudEvent
from ahanroba_common.ids import new_id
from ahanroba_common.lexicon import canonical_city
from ahanroba_common.platform import CoreError, CoreUnavailable
from ahanroba_common.spare import shared

log = structlog.get_logger()
CONSUMER = "ahanroba-api"
PUBLIC_TOPICS = tuple(sorted({topic for topic, _ in PUBLIC_EVENTS.values()}))


async def receive(services: Services, topic: str, event: CloudEvent) -> None:
    if topic in PUBLIC_TOPICS:
        await webhooks.fan_out(services, event)
    else:
        await handle(services, topic, event)


async def _claim(session: AsyncSession, event: CloudEvent, consumer: str) -> bool:
    result = await session.execute(
        insert(ProcessedEvent)
        .values(consumer=consumer, event_id=event.id)
        .on_conflict_do_nothing()
        .returning(ProcessedEvent.id)
    )
    return result.scalar() is not None


async def _scope(session: AsyncSession, tenant_id: str | None) -> None:
    if tenant_id:
        await session.execute(text("select set_config('app.rls_bypass', 'off', true)"))
        await set_tenant(session, tenant_id)
    else:
        await set_tenant(session, None)


def _bundled_platform(services: Services) -> bool:
    settings = services.settings
    return not (settings.shared_core_url or settings.ecosystem_mcp_url or settings.kadr_api_url)


async def handle(
    services: Services, topic: str, event: CloudEvent, consumer: str = CONSUMER
) -> bool:
    tenant = event.tenantid or event.data.get("org_id") or event.data.get("tenant_id")
    async with services.sessionmaker() as session, session.begin():
        await set_tenant(session, None)
        if not await _claim(session, event, consumer):
            return False
        await _scope(session, tenant)
        handler = HANDLERS.get(event.type)
        if handler is None:
            return True
        if handler is _dsr and "contact_hashes" in event.data and includes_ahanroba(event.data):
            if not _bundled_platform(services):
                raise ValueError("Bundled data request on a shared connection")
            receipt, digest = bundled_request(topic, event)
            await _answer_dsr(
                services, session, receipt, [digest], event.data["kind"], bundled=True
            )
        else:
            await handler(services, session, tenant, event.data)
        log.info("event_handled", type=event.type, event_id=event.id)
        return True


async def _message_received(
    services: Services, session: AsyncSession, tenant: str | None, data: dict[str, Any]
) -> None:
    if tenant is None:
        return
    if data.get("kind") == "contact_request_declined":
        req = await session.get(NetworkContactRequest, data.get("ref"))
        if req is not None and req.status == RequestStatus.PENDING:
            req.status = str(RequestStatus.DECLINED)
            req.decided_at = now()
        return
    await replies.handle_inbound(services, session, tenant, data)


async def _delivered(
    services: Services, session: AsyncSession, tenant: str | None, data: dict[str, Any]
) -> None:
    if tenant:
        await replies.handle_delivery(session, tenant, data, failed=False)


async def _failed(
    services: Services, session: AsyncSession, tenant: str | None, data: dict[str, Any]
) -> None:
    if tenant:
        await replies.handle_delivery(session, tenant, data, failed=True)


async def _complained(
    services: Services, session: AsyncSession, tenant: str | None, data: dict[str, Any]
) -> None:
    if tenant:
        await replies.handle_complaint(session, tenant, data)


async def _unsubscribed(
    services: Services, session: AsyncSession, tenant: str | None, data: dict[str, Any]
) -> None:
    if tenant is None:
        return
    digest = str(data.get("contact_hash"))
    channel = data.get("channel")
    talent_ids = sorted(
        set(
            (
                await session.scalars(
                    select(ContactPoint.talent_id).where(ContactPoint.value_hash == digest)
                )
            ).all()
        )
    )
    for tid in talent_ids:
        await replies.opt_out(
            services,
            session,
            tenant,
            tid,
            channel if channel in {"email", "sms"} else None,
            PreferenceSource.COMMS,
        )
    await session.flush()
    await cty.recompute(session, tenant, talent_ids)


async def _approval(
    services: Services, session: AsyncSession, tenant: str | None, data: dict[str, Any]
) -> None:
    if tenant:
        await lifecycle.on_approval(services, session, tenant, data)
        await missions.on_approval(session, tenant, data)


async def _visibility(
    services: Services, session: AsyncSession, tenant: str | None, data: dict[str, Any]
) -> None:
    if data.get("visibility") == "discoverable":
        return
    ref = f"network:{data.get('profile_id')}"
    accepted = set(
        (
            await session.scalars(
                select(NetworkContactRequest.tenant_id).where(
                    NetworkContactRequest.resana_profile_id == data.get("profile_id"),
                    NetworkContactRequest.status == RequestStatus.ACCEPTED,
                )
            )
        ).all()
    )
    members = (
        await session.scalars(select(PoolMembership).where(PoolMembership.talent_ref == ref))
    ).all()
    removed = 0
    for m in members:
        if m.tenant_id not in accepted:
            await session.delete(m)
            removed += 1
    hidden = (
        ShortlistItem.talent_ref == ref,
        ShortlistItem.tenant_id.notin_(accepted) if accepted else ShortlistItem.talent_ref == ref,
    )
    affected = (
        await session.scalars(select(ShortlistItem.tenant_id).where(*hidden).distinct())
    ).all()
    for item_tenant in affected:
        await session.execute(
            update(ShortlistItem)
            .where(*hidden, ShortlistItem.tenant_id == item_tenant)
            .values(
                talent_ref=None,
                headline=texts.text(
                    "shortlist.profile_hidden", await org_locale(session, item_tenant)
                ),
                draft_message=None,
                decision="discarded",
            )
        )
    log.info("network_refs_removed", profile_hash=str(hash(ref))[-6:], removed=removed)


async def _consent_granted(
    services: Services, session: AsyncSession, tenant: str | None, data: dict[str, Any]
) -> None:
    if tenant is None or data.get("purpose") != "contact_request":
        return
    req = await session.get(NetworkContactRequest, data.get("ref"))
    if req is None or req.status not in {RequestStatus.PENDING}:
        return
    try:
        profile = await services.platform.get_profile(str(data.get("profile_id")), org_id=tenant)
    except CoreError, CoreUnavailable:
        profile = {}
    policy = await retention_policy(session, tenant)
    locale = await org_locale(session, tenant)
    existing = await session.scalar(
        select(TalentRecord).where(TalentRecord.resana_profile_ref == req.resana_profile_id)
    )
    current = now()
    if existing is None:
        record = TalentRecord(
            id=new_id("tal"),
            tenant_id=tenant,
            name_fa=profile.get("name_fa"),
            name_en=profile.get("name_en"),
            headline=profile.get("headline"),
            location=canonical_city(str(profile.get("city") or ""))
            if profile.get("city")
            else None,
            remote_ok=profile.get("remote_ok"),
            experience_years=profile.get("experience_years"),
            skills=list(profile.get("skills") or []),
            industries=list(profile.get("industries") or []),
            companies=[],
            experiences=[],
            education=[],
            links=[],
            resana_profile_ref=req.resana_profile_id,
            primary_source=str(SourceType.RESANA_NETWORK),
            primary_basis=str(LawfulBasis.EXPLICIT_CONSENT),
            owner_id=req.requested_by,
            last_interaction_at=current,
            retention_until=policy.retention_until(current),
            field_provenance={},
            field_confidence={},
        )
        session.add(record)
        await session.flush()
        tid = record.id
    else:
        tid = existing.id
    session.add(
        Provenance(
            id=new_id("prv"),
            tenant_id=tenant,
            talent_id=tid,
            source_type=str(SourceType.RESANA_NETWORK),
            collected_at=current,
            lawful_basis=str(LawfulBasis.EXPLICIT_CONSENT),
            notice_given=True,
            evidence_ref=f"grant:{data.get('grant_id')}",
            description=texts.text("provenance.network_consent", locale),
            fields=["*"],
        )
    )
    req.status = str(RequestStatus.ACCEPTED)
    req.decided_at = current
    req.talent_id = tid
    await add_timeline(
        session,
        tenant,
        tid,
        TimelineKind.CONTACT_REQUEST,
        summary=texts.text("timeline.contact_request_accepted", locale),
        ref=req.id,
        retention=policy,
    )
    await session.flush()
    await cty.recompute(session, tenant, [tid])
    emit_index(session, tenant, [tid])
    notify(
        session,
        tenant,
        [req.requested_by],
        "contact_request_accepted",
        link=f"/talent/{tid}",
    )


async def _consent_revoked(
    services: Services, session: AsyncSession, tenant: str | None, data: dict[str, Any]
) -> None:
    pid = data.get("profile_id")
    if pid:
        await session.execute(
            update(TalentRecord)
            .where(TalentRecord.resana_profile_ref == pid)
            .values(resana_profile_ref=None)
        )


async def _dsr(
    services: Services, session: AsyncSession, tenant: str | None, data: dict[str, Any]
) -> None:
    """Core's request about one person, by the contacts they proved are theirs: ``access`` sends
    back what every company here keeps, ``delete`` erases it. Core gets one answer."""
    dsr_id = privacy_request_id(data)
    if dsr_id is None:
        return
    subject = data["subject"]
    hashes = [
        contact_hash(services.hash_key, kind, value)
        for kind, field in (("email", "emails"), ("phone", "phones"))
        for raw in subject.get(field) or []
        if (value := normalize_contact(kind, str(raw)))
    ]
    await _answer_dsr(services, session, dsr_id, hashes, data["kind"], bundled=False)


async def _answer_dsr(
    services: Services,
    session: AsyncSession,
    dsr_id: str,
    hashes: list[str],
    operation: str,
    *,
    bundled: bool,
) -> None:
    rows = (
        await session.execute(
            select(ContactPoint.tenant_id, ContactPoint.talent_id).where(
                ContactPoint.value_hash.in_(hashes)
            )
        )
    ).all()
    by_tenant: dict[str, set[str]] = {}
    for t, tid in rows:
        by_tenant.setdefault(t, set()).add(tid)
    kind = DsrKind.DELETE if operation == "delete" else DsrKind.EXPORT
    summary: dict[str, Any] = {"companies": len(by_tenant), "matched": 0}
    exported = []
    for t, ids in by_tenant.items():
        await session.execute(text("select set_config('app.rls_bypass', 'on', true)"))
        task = await compliance.open_dsr(
            services,
            session,
            t,
            kind=kind,
            talent_ids=sorted(ids),
            source="core",
            core_dsr_id=dsr_id,
        )
        result = await compliance.execute_dsr(services, session, t, task)
        summary["matched"] += len(ids)
        if "data" in result:
            exported.append(result["data"])
    payload: dict[str, Any] = {"status": "completed", "summary": summary}
    if bundled:
        payload["matched"] = summary["matched"]
        if exported:
            services.storage.require_public()
            key = f"dsr/{dsr_id}/{new_id('exp')}.json"
            await services.storage.put(
                key, json.dumps(exported, ensure_ascii=False).encode(), "application/json"
            )
            payload["url"] = services.storage.presign_get(
                key, expires=86400 * 3, filename=f"{dsr_id}.json"
            )
    elif kind == DsrKind.EXPORT:
        summary["data"] = exported
    answer = json.dumps(payload, default=str)
    session.add(
        OutboxEvent(
            id=new_id("evt"),
            topic=ANSWERS,
            key=dsr_id,
            type="core.dsr.answer",
            payload=answer.encode(),
        )
    )


async def _membership(
    services: Services, session: AsyncSession, tenant: str | None, data: dict[str, Any]
) -> None:
    org_id = str(data.get("org_id") or tenant or "")
    if not org_id:
        return
    keys = [f"members:{org_id}"]
    if data.get("user_id"):
        keys.append(f"authz:{data['user_id']}:{org_id}")
    await shared(services.redis).delete(*keys)


async def _entitlement(
    services: Services, session: AsyncSession, tenant: str | None, data: dict[str, Any]
) -> None:
    if tenant:
        await shared(services.redis).delete(f"entitlements:{tenant}")


async def _export(
    services: Services, session: AsyncSession, tenant: str | None, data: dict[str, Any]
) -> None:
    job = await session.get(ExportJob, data.get("export_id"))
    if job is not None and job.status == "pending":
        await run_export(services, session, job)


async def _deliver_notification(
    services: Services, session: AsyncSession, tenant: str | None, data: dict[str, Any]
) -> None:
    if tenant is None:
        return
    kind = str(data.get("kind") or "info")
    message = data.get("message")
    notification_id = str(data.get("notification_id") or new_id("ntf"))
    eligible = None
    if kind == "campaign_pending_approval" and _bundled_platform(services):
        if (
            not isinstance(message, dict)
            or message.get("key") != kind
            or data.get("link") != "/approvals"
        ):
            return
        eligible = {
            m["user_id"]
            for m in await services.platform.org_members(tenant)
            if m.get("role") in {"owner", "admin"} and m.get("status", "active") == "active"
        }
    for uid in data.get("user_ids") or []:
        if eligible is not None and uid not in eligible:
            continue
        prefs, _ = await user_settings(session, tenant, str(uid))
        delivery = {}
        if eligible is not None:
            selected = prefs.notifications.get("campaign_pending_approval", [])
            channels = [name for name in ("in_app", "email") if name in selected]
            if not channels:
                continue
            delivery["channels"] = channels
        title, body = (
            notification_text(message, prefs.locale)
            if isinstance(message, dict)
            else (data.get("title"), data.get("body"))
        )
        try:
            await services.platform.notify(
                {
                    "user_ids": [uid],
                    "org_id": tenant,
                    "kind": kind,
                    **delivery,
                    **({"topic": topic} if (topic := topic_of(kind)) else {}),
                    "title": title,
                    "body": body,
                    "link": data.get("link"),
                },
                org_id=tenant,
                key=f"{notification_id}:{uid}",
            )
        except CoreError:
            log.warning("notification_rejected", kind=kind)


HANDLERS = {
    "core.message.received": _message_received,
    "core.message.delivered": _delivered,
    "core.message.failed": _failed,
    "core.message.complained": _complained,
    "core.contact.unsubscribed": _unsubscribed,
    "core.approval.decided": _approval,
    "core.profile.visibility_changed": _visibility,
    "core.profile.deleted": _visibility,
    "core.consent.granted": _consent_granted,
    "core.consent.revoked": _consent_revoked,
    "core.dsr.requested": _dsr,
    "core.org.membership_changed": _membership,
    "core.member.added": _membership,
    "core.member.role_changed": _membership,
    "core.member.removed": _membership,
    "core.entitlement.changed": _entitlement,
    "ahanroba.export.requested": _export,
    "ahanroba.notification.requested": _deliver_notification,
}
