import csv
import io
import json
from datetime import timedelta
from typing import Any

from sqlalchemy import and_, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from ahanroba_api.container import Services
from ahanroba_api.context import Ctx
from ahanroba_api.domain.enums import (
    CampaignGoal,
    ContactState,
    DsrKind,
    JobStatus,
    LawfulBasis,
    PreferenceState,
    RecordStatus,
)
from ahanroba_api.domain.roles import Action
from ahanroba_api.models import (
    Contactability,
    ContactPoint,
    ContactPreference,
    DsrTask,
    Note,
    OutboundMessage,
    Provenance,
    TalentRecord,
    TimelineEvent,
)
from ahanroba_api.schemas.common import TalentSummary
from ahanroba_api.schemas.work import CampaignIn, CampaignOut
from ahanroba_api.services import talent as talent_svc
from ahanroba_api.services.core import audit, now, org_settings, org_text, retention_policy
from ahanroba_api.services.text_search import matches
from ahanroba_common.errors import Problem
from ahanroba_common.ids import new_id
from ahanroba_common.platform import CoreError, CoreUnavailable

DSR_DEADLINE = timedelta(hours=72)


async def summary(ctx: Ctx) -> dict[str, Any]:
    ctx.require(Action.COMPLIANCE_READ)
    s = ctx.session
    total = (
        await s.scalar(
            select(func.count()).select_from(TalentRecord).where(TalentRecord.merged_into.is_(None))
        )
        or 0
    )
    with_prov = (
        await s.scalar(
            select(func.count(func.distinct(Provenance.talent_id)))
            .join(TalentRecord, TalentRecord.id == Provenance.talent_id)
            .where(TalentRecord.merged_into.is_(None))
        )
        or 0
    )
    bases = dict(
        (
            await s.execute(
                select(TalentRecord.primary_basis, func.count())
                .where(TalentRecord.merged_into.is_(None))
                .group_by(TalentRecord.primary_basis)
            )
        ).all()
    )
    sources = dict(
        (
            await s.execute(
                select(TalentRecord.primary_source, func.count())
                .where(TalentRecord.merged_into.is_(None))
                .group_by(TalentRecord.primary_source)
            )
        ).all()
    )
    states = (
        await s.execute(
            select(Contactability.channel, Contactability.state, func.count()).group_by(
                Contactability.channel, Contactability.state
            )
        )
    ).all()
    by_channel: dict[str, dict[str, int]] = {}
    for ch, st, n in states:
        by_channel.setdefault(ch, {})[st] = int(n)
    since = now() - timedelta(days=30)
    unsubscribes = (
        await s.scalar(
            select(func.count())
            .select_from(ContactPreference)
            .where(
                ContactPreference.state == PreferenceState.OPTED_OUT, ContactPreference.at >= since
            )
        )
        or 0
    )
    complaints = (
        await s.scalar(
            select(func.count())
            .select_from(OutboundMessage)
            .where(OutboundMessage.at >= since, OutboundMessage.status == "complained")
        )
        or 0
    )
    settings, _ = await org_settings(s, ctx.org_id)
    lead = now() + timedelta(days=settings.re_permission_lead_days)
    near_retention = (
        await s.scalar(
            select(func.count())
            .select_from(TalentRecord)
            .where(
                TalentRecord.merged_into.is_(None),
                TalentRecord.retention_until.is_not(None),
                TalentRecord.retention_until <= lead,
            )
        )
        or 0
    )
    dsr_open = (
        await s.scalar(
            select(func.count()).select_from(DsrTask).where(DsrTask.status != JobStatus.COMPLETED)
        )
        or 0
    )
    result: dict[str, Any] = {
        "records": int(total),
        "provenance_coverage": round(with_prov / total, 4) if total else 1.0,
        "lawful_basis": {str(k): int(v) for k, v in bases.items()},
        "sources": {str(k): int(v) for k, v in sources.items()},
        "contactability": by_channel,
        "unsubscribes_30d": int(unsubscribes),
        "complaints_30d": int(complaints),
        "unknown_basis": int(bases.get(LawfulBasis.UNKNOWN, 0)),
        "near_retention": int(near_retention),
        "dsr_open": int(dsr_open),
        "retention_months": settings.retention_months,
    }
    if not ctx.can(Action.COMPLIANCE_WRITE):
        result = {
            k: result[k]
            for k in (
                "records",
                "provenance_coverage",
                "lawful_basis",
                "contactability",
                "unknown_basis",
                "near_retention",
            )
        }
    return result


async def _summaries(ctx: Ctx, records: list[TalentRecord]) -> list[TalentSummary]:
    return await talent_svc.summaries(ctx, records)


async def record_queue(
    ctx: Ctx, limit: int, *, due_within: int | None = None, q: str = "", offset: int = 0
) -> list[TalentSummary]:
    ctx.require(Action.COMPLIANCE_WRITE)
    stmt = select(TalentRecord).where(TalentRecord.merged_into.is_(None))
    if due_within is None:
        # An archive action resolves the review item. Never offer to archive it again.
        stmt = stmt.where(
            TalentRecord.primary_basis == LawfulBasis.UNKNOWN,
            TalentRecord.status != RecordStatus.ARCHIVED,
        ).order_by(TalentRecord.created_at)
    else:
        stmt = stmt.where(
            TalentRecord.retention_until.is_not(None),
            TalentRecord.retention_until <= now() + timedelta(days=due_within),
        ).order_by(TalentRecord.retention_until)
    if q.strip():
        stmt = stmt.where(
            matches(
                q,
                TalentRecord.name_fa,
                TalentRecord.name_en,
                TalentRecord.headline,
                TalentRecord.location,
                TalentRecord.primary_source,
                func.array_to_string(TalentRecord.skills, " "),
            )
        )
    rows = await ctx.session.scalars(stmt.order_by(TalentRecord.id).offset(offset).limit(limit))
    return await _summaries(ctx, list(rows))


async def unknown_queue(ctx: Ctx, limit: int) -> list[TalentSummary]:
    return await record_queue(ctx, limit)


async def retention_due(ctx: Ctx, due_within: int, limit: int) -> list[TalentSummary]:
    return await record_queue(ctx, limit, due_within=due_within)


async def re_permission_candidates(session: AsyncSession) -> list[str]:
    stale = select(Contactability.talent_id).where(
        Contactability.state == ContactState.RE_PERMISSION_ONLY
    )
    policy_lead = now() + timedelta(days=60)
    rows = await session.scalars(
        select(TalentRecord.id).where(
            TalentRecord.merged_into.is_(None),
            TalentRecord.status != RecordStatus.DO_NOT_CONTACT,
            TalentRecord.primary_basis != LawfulBasis.UNKNOWN,
            or_(
                TalentRecord.id.in_(stale),
                and_(
                    TalentRecord.retention_until.is_not(None),
                    TalentRecord.retention_until <= policy_lead,
                ),
            ),
        )
    )
    return sorted(set(rows.all()))


async def re_permission_campaign(ctx: Ctx) -> CampaignOut:
    ctx.require(Action.COMPLIANCE_WRITE)
    from ahanroba_api.campaigns.service import create

    ids = await re_permission_candidates(ctx.session)
    if not ids:
        raise Problem(409, "invalid-state", detail="No records are due for re-permission")
    return await create(
        ctx,
        CampaignIn.model_validate(
            {
                "name": await org_text(
                    ctx.session, ctx.org_id, "campaign.re_permission", date=now().date().isoformat()
                ),
                "goal": str(CampaignGoal.RE_PERMISSION),
                "audience": {"kind": "re_permission"},
            }
        ),
    )


async def dsr_list(
    ctx: Ctx, *, limit: int = 200, q: str = "", offset: int = 0
) -> list[dict[str, Any]]:
    ctx.require(Action.COMPLIANCE_WRITE)
    stmt = select(DsrTask)
    if q.strip():
        stmt = stmt.where(
            matches(
                q,
                DsrTask.id,
                DsrTask.core_dsr_id,
                DsrTask.kind,
                DsrTask.source,
                DsrTask.status,
            )
        )
    rows = (
        await ctx.session.scalars(
            stmt.order_by(DsrTask.created_at.desc(), DsrTask.id.desc()).offset(offset).limit(limit)
        )
    ).all()
    return [
        {
            "id": d.id,
            "core_dsr_id": d.core_dsr_id,
            "kind": d.kind,
            "source": d.source,
            "matched": len(d.matched_talent_ids or []),
            "status": d.status,
            "due_at": d.due_at.isoformat(),
            "created_at": d.created_at.isoformat(),
            "completed_at": d.completed_at.isoformat() if d.completed_at else None,
            "overdue": d.status != JobStatus.COMPLETED and d.due_at < now(),
        }
        for d in rows
    ]


async def export_bundle(
    services: Services, session: AsyncSession, tenant_id: str, talent_ids: list[str]
) -> bytes:
    records = (
        await session.scalars(select(TalentRecord).where(TalentRecord.id.in_(talent_ids)))
    ).all()
    out: list[dict[str, Any]] = []
    for r in records:
        contacts = (
            await session.scalars(select(ContactPoint).where(ContactPoint.talent_id == r.id))
        ).all()
        prov = (await session.scalars(select(Provenance).where(Provenance.talent_id == r.id))).all()
        notes = (await session.scalars(select(Note.body).where(Note.talent_id == r.id))).all()
        events = (
            await session.scalars(select(TimelineEvent).where(TimelineEvent.talent_id == r.id))
        ).all()
        out.append(
            {
                "record": talent_svc.snapshot(r) | {"id": r.id},
                "contacts": [
                    {"type": c.type, "value": services.cipher.decrypt(tenant_id, c.value_encrypted)}
                    for c in contacts
                ],
                "provenance": [
                    {
                        "source": p.source_type,
                        "basis": p.lawful_basis,
                        "collected_at": p.collected_at.isoformat() if p.collected_at else None,
                        "description": p.description,
                    }
                    for p in prov
                ],
                "notes": list(notes),
                "timeline": [
                    {"kind": e.kind, "at": e.at.isoformat(), "summary": e.summary} for e in events
                ],
            }
        )
    return json.dumps(
        {"tenant": tenant_id, "generated_at": now().isoformat(), "records": out},
        ensure_ascii=False,
        indent=2,
    ).encode()


async def execute_dsr(
    services: Services, session: AsyncSession, tenant_id: str, task: DsrTask
) -> dict[str, Any]:
    """Export or erase. A request from Core covers every company, so its answer is sent once by
    the caller (events.consumers); an export for it goes back inside that answer."""
    ids = list(task.matched_talent_ids or [])
    result: dict[str, Any] = {"matched": len(ids)}
    if task.kind == DsrKind.EXPORT and task.core_dsr_id:
        result["data"] = json.loads(await export_bundle(services, session, tenant_id, ids))
    elif task.kind == DsrKind.EXPORT:
        services.storage.require_public()
        key = f"tenants/{tenant_id}/dsr/{task.id}.json"
        await services.storage.put(
            key, await export_bundle(services, session, tenant_id, ids), "application/json"
        )
        result["file_key"] = key
        result["url"] = services.storage.presign_get(
            key, expires=86400 * 3, filename=f"{task.id}.json"
        )
    else:
        hashes = list(
            (
                await session.scalars(
                    select(ContactPoint.value_hash).where(ContactPoint.talent_id.in_(ids))
                )
            ).all()
        )
        for h in hashes:
            try:
                await services.platform.suppress(tenant_id, "all", h, "dsr_delete")
            except CoreError, CoreUnavailable:
                continue
        files = list(
            (
                await session.scalars(
                    select(TalentRecord.resume_file_key).where(
                        TalentRecord.id.in_(ids), TalentRecord.resume_file_key.is_not(None)
                    )
                )
            ).all()
        )
        for file_key in files:
            if file_key:
                await services.storage.delete_prefix(file_key)
        result["deleted"] = await talent_svc.purge(session, tenant_id, ids)
        result["suppression_hashes_kept"] = len(hashes)
    task.status = str(JobStatus.COMPLETED)
    task.completed_at = now()
    task.result = {k: v for k, v in result.items() if k not in ("url", "data")}
    audit(session, tenant_id, None, f"dsr.{task.kind}", task.id, matched=len(ids))
    return result


async def open_dsr(
    services: Services,
    session: AsyncSession,
    tenant_id: str,
    *,
    kind: DsrKind,
    talent_ids: list[str],
    source: str,
    core_dsr_id: str | None = None,
) -> DsrTask:
    task = DsrTask(
        id=new_id("dsr"),
        tenant_id=tenant_id,
        core_dsr_id=core_dsr_id,
        kind=str(kind),
        source=source,
        matched_talent_ids=talent_ids,
        status=str(JobStatus.PENDING),
        due_at=now() + DSR_DEADLINE,
    )
    session.add(task)
    await session.flush()
    return task


async def retention_sweep(
    services: Services, session: AsyncSession, tenant_id: str
) -> dict[str, int]:
    policy = await retention_policy(session, tenant_id)
    current = now()
    expired = list(
        (
            await session.scalars(
                select(TalentRecord.id).where(
                    TalentRecord.merged_into.is_(None),
                    TalentRecord.retention_until.is_not(None),
                    TalentRecord.retention_until < current,
                )
            )
        ).all()
    )
    grace = list(
        (
            await session.scalars(
                select(TalentRecord.id).where(
                    TalentRecord.id.in_(expired),
                    TalentRecord.status == RecordStatus.ARCHIVED,
                    TalentRecord.retention_until < current - timedelta(days=30),
                )
            )
        ).all()
    )
    to_archive = [t for t in expired if t not in grace]
    if to_archive:
        await session.execute(
            update(TalentRecord)
            .where(TalentRecord.id.in_(to_archive))
            .values(status=str(RecordStatus.ARCHIVED))
        )
    deleted = 0
    if grace:
        hashes = list(
            (
                await session.scalars(
                    select(ContactPoint.value_hash).where(ContactPoint.talent_id.in_(grace))
                )
            ).all()
        )
        for h in hashes:
            try:
                await services.platform.suppress(tenant_id, "all", h, "retention")
            except CoreError, CoreUnavailable:
                continue
        deleted = await talent_svc.purge(session, tenant_id, grace)
    audit(
        session,
        tenant_id,
        None,
        "retention.sweep",
        None,
        archived=len(to_archive),
        deleted=deleted,
        months=policy.months,
    )
    return {"archived": len(to_archive), "deleted": deleted}


def csv_bytes(rows: list[dict[str, Any]], header: list[str], watermark: str) -> bytes:
    buf = io.StringIO()
    buf.write(f"# {watermark}\n")
    writer = csv.DictWriter(buf, fieldnames=header, extrasaction="ignore")
    writer.writeheader()
    writer.writerows(rows)
    return buf.getvalue().encode("utf-8-sig")
