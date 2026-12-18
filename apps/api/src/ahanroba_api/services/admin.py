from collections import Counter, defaultdict
from datetime import datetime, timedelta
from typing import Any

from pydantic import ValidationError
from sqlalchemy import and_, case, exists, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from ahanroba_api.campaigns import lifecycle
from ahanroba_api.campaigns.capacity import pending_emails
from ahanroba_api.container import Services
from ahanroba_api.context import Ctx
from ahanroba_api.domain import freshness as fresh
from ahanroba_api.domain.enums import (
    CampaignStatus,
    JobStatus,
    PauseReason,
    PoolStage,
    RecordStatus,
    ReplyClass,
    TaskStatus,
)
from ahanroba_api.domain.org_settings import (
    OrgSettings,
    OrgSettingsPatch,
    UserSettings,
    UserSettingsPatch,
    apply_patch,
    apply_user_patch,
)
from ahanroba_api.domain.roles import MATRIX, Action
from ahanroba_api.domain.stages import StageChange, funnel
from ahanroba_api.http import check_if_match, etag_for
from ahanroba_api.models import (
    AuditEntry,
    Campaign,
    ContactPoint,
    ExportJob,
    NetworkContactRequest,
    NetworkView,
    OrgSettingsRow,
    OutboundMessage,
    OutreachSuspension,
    Pool,
    PoolMembership,
    PoolStageChange,
    Provenance,
    Reply,
    SavedSearch,
    Sender,
    SourcingMission,
    TalentRecord,
    Task,
    UserSettingsRow,
)
from ahanroba_api.schemas.work import ApprovalOut, ExportIn, ExportOut, MemberInfo, MeOut
from ahanroba_api.services import compliance
from ahanroba_api.services.core import (
    USAGE_DEFAULTS,
    admin_ids,
    audit,
    configured_limit,
    emit,
    entitlements,
    notify,
    now,
    org_members,
    org_settings,
    pending_records,
    user_settings,
)
from ahanroba_api.services.pools import visible_to
from ahanroba_common.errors import Problem
from ahanroba_common.events import Topics
from ahanroba_common.ids import new_id
from ahanroba_common.platform import CoreError, CoreUnavailable

EXPORT_PER_DAY = 3
EXPORT_TTL = timedelta(hours=24)


def _range(date_from: datetime | None, date_to: datetime | None) -> tuple[datetime, datetime]:
    end = date_to or now()
    return date_from or end - timedelta(days=30), end


async def _pool_funnel(ctx: Ctx, start: datetime, end: datetime) -> dict[str, Any]:
    s = ctx.session
    names = dict((await s.execute(select(Pool.id, Pool.name).where(visible_to(ctx)))).all())
    added = dict(
        (
            await s.execute(
                select(PoolMembership.pool_id, func.count())
                .where(
                    PoolMembership.added_at.between(start, end),
                    PoolMembership.pool_id.in_(names),
                )
                .group_by(PoolMembership.pool_id)
            )
        ).all()
    )
    changes: dict[str, list[StageChange]] = defaultdict(list)
    for pool_id, ref, to_stage, reason, at in (
        await s.execute(
            select(
                PoolStageChange.pool_id,
                PoolStageChange.talent_ref,
                PoolStageChange.to_stage,
                PoolStageChange.reason,
                PoolStageChange.at,
            ).where(PoolStageChange.at.between(start, end), PoolStageChange.pool_id.in_(names))
        )
    ).all():
        changes[pool_id].append(StageChange(ref, PoolStage(to_stage), reason, at))
    items = [
        {"pool_id": pool_id, "name": name, **funnel(changes[pool_id], int(added.get(pool_id, 0)))}
        for pool_id, name in names.items()
        if changes.get(pool_id) or added.get(pool_id)
    ]
    items.sort(key=lambda r: (-r["contacted"], -r["added"], r["name"]))
    everyone = [
        StageChange(f"{pool_id}:{c.person}", c.to_stage, c.reason, c.at)
        for pool_id, pool_changes in changes.items()
        for c in pool_changes
    ]
    return {"items": items, "totals": funnel(everyone, sum(int(n) for n in added.values()))}


async def _freshness(ctx: Ctx) -> dict[str, Any]:
    s = ctx.session
    current = now()
    live = and_(TalentRecord.merged_into.is_(None), TalentRecord.status != RecordStatus.ARCHIVED)
    fresh_edge, recent_edge, aging_edge = fresh.resume_edges(current.date())
    resume_band = case(
        (TalentRecord.resume_date.is_(None), "none"),
        (TalentRecord.resume_date >= fresh_edge, "fresh"),
        (TalentRecord.resume_date >= recent_edge, "recent"),
        (TalentRecord.resume_date >= aging_edge, "aging"),
        else_="stale",
    ).label("band")
    d30, d90, d180, d365 = fresh.contact_edges(current)
    contact_band = case(
        (TalentRecord.last_interaction_at.is_(None), "never"),
        (TalentRecord.last_interaction_at >= d30, "d30"),
        (TalentRecord.last_interaction_at >= d90, "d90"),
        (TalentRecord.last_interaction_at >= d180, "d180"),
        (TalentRecord.last_interaction_at >= d365, "d365"),
        else_="older",
    ).label("band")
    quiet = or_(
        TalentRecord.last_interaction_at.is_(None),
        TalentRecord.last_interaction_at < fresh.quiet_since(current),
    )
    resume_age: dict[str, int] = {
        str(band): int(count)
        for band, count in (
            await s.execute(select(resume_band, func.count()).where(live).group_by("band"))
        ).all()
    }
    last_contact: dict[str, int] = {
        str(band): int(count)
        for band, count in (
            await s.execute(select(contact_band, func.count()).where(live).group_by("band"))
        ).all()
    }
    filled = (
        await s.execute(
            select(
                func.count(),
                func.count().filter(quiet),
                func.count().filter(func.coalesce(TalentRecord.headline, "") != ""),
                func.count().filter(func.coalesce(TalentRecord.location, "") != ""),
                func.count().filter(func.cardinality(TalentRecord.skills) > 0),
                func.count().filter(TalentRecord.experience_years.is_not(None)),
                func.count().filter(
                    or_(
                        TalentRecord.resume_file_key.is_not(None),
                        func.coalesce(TalentRecord.resume_text, "") != "",
                    )
                ),
                func.count().filter(exists().where(ContactPoint.talent_id == TalentRecord.id)),
            ).where(live)
        )
    ).one()
    total, quiet_count = int(filled[0]), int(filled[1])
    pools = (
        await s.execute(
            select(Pool.id, Pool.name, func.count(), func.count().filter(quiet))
            .join(PoolMembership, PoolMembership.pool_id == Pool.id)
            .join(TalentRecord, TalentRecord.id == PoolMembership.talent_ref)
            .where(live, visible_to(ctx))
            .group_by(Pool.id, Pool.name)
        )
    ).all()
    sources = (
        await s.execute(
            select(TalentRecord.primary_source, func.count(), func.count().filter(quiet))
            .where(live)
            .group_by(TalentRecord.primary_source)
        )
    ).all()
    return {
        "kind": "freshness",
        "as_of": current.isoformat(),
        "quiet_days": fresh.QUIET_DAYS,
        "total": total,
        "quiet": {"records": quiet_count, "share": fresh.share(quiet_count, total)},
        "resume_age": fresh.ordered(resume_age, fresh.RESUME_BUCKETS, "bucket"),
        "last_contact": fresh.ordered(last_contact, fresh.CONTACT_BUCKETS, "bucket"),
        "completeness": [
            {"field": name, "records": int(count), "share": fresh.share(int(count), total)}
            for name, count in zip(fresh.FIELDS, filled[2:], strict=True)
        ],
        "pools": sorted(
            (
                {
                    "pool_id": pool_id,
                    "name": name,
                    "members": int(members),
                    "quiet": int(quiet_members),
                    "share": fresh.share(int(quiet_members), int(members)),
                }
                for pool_id, name, members, quiet_members in pools
            ),
            key=lambda row: (-int(row["quiet"]), str(row["name"])),
        ),
        "sources": sorted(
            (
                {
                    "source": source,
                    "records": int(records),
                    "quiet": int(quiet_records),
                    "share": fresh.share(int(quiet_records), int(records)),
                }
                for source, records, quiet_records in sources
            ),
            key=lambda row: (-int(row["records"]), str(row["source"])),
        ),
    }


async def report(
    ctx: Ctx, kind: str, date_from: datetime | None, date_to: datetime | None
) -> dict[str, Any]:
    ctx.require(Action.REPORTS_AGGREGATE)
    if kind == "freshness":
        return await _freshness(ctx)
    start, end = _range(date_from, date_to)
    s = ctx.session
    if kind == "campaigns":
        rows = (
            await s.execute(
                select(
                    Campaign.id,
                    Campaign.name,
                    Campaign.status,
                    Campaign.goal,
                    OutboundMessage.channel,
                    OutboundMessage.status,
                    func.count(),
                )
                .join(OutboundMessage, OutboundMessage.campaign_id == Campaign.id)
                .where(OutboundMessage.at.between(start, end))
                .group_by(
                    Campaign.id,
                    Campaign.name,
                    Campaign.status,
                    Campaign.goal,
                    OutboundMessage.channel,
                    OutboundMessage.status,
                )
            )
        ).all()
        replies = (
            await s.execute(
                select(
                    Reply.campaign_id,
                    func.coalesce(Reply.human_override, Reply.class_),
                    func.count(),
                )
                .where(Reply.received_at.between(start, end), Reply.campaign_id.is_not(None))
                .group_by(Reply.campaign_id, func.coalesce(Reply.human_override, Reply.class_))
            )
        ).all()
        table: dict[str, dict[str, Any]] = {}
        for cid, name, status, goal, channel, mstatus, n in rows:
            row = table.setdefault(
                cid,
                {
                    "campaign_id": cid,
                    "name": name,
                    "status": status,
                    "goal": goal,
                    "sent": 0,
                    "delivered": 0,
                    "bounced": 0,
                    "replied": 0,
                    "positive": 0,
                    "unsubscribed": 0,
                    "channels": Counter(),
                },
            )
            row["sent"] += n
            row["channels"][channel] += n
            if mstatus == "delivered":
                row["delivered"] += n
            if mstatus == "bounced":
                row["bounced"] += n
        for reply_campaign, klass, n in replies:
            entry = table.get(reply_campaign) if reply_campaign else None
            if entry is None:
                continue
            entry["replied"] += n
            if klass == ReplyClass.INTERESTED:
                entry["positive"] += n
            if klass == ReplyClass.UNSUBSCRIBE:
                entry["unsubscribed"] += n
        items = [
            {
                **r,
                "channels": dict(r["channels"]),
                "reply_rate": round(r["replied"] / r["delivered"], 3) if r["delivered"] else 0.0,
            }
            for r in table.values()
        ]
        return {"kind": kind, "from": start.isoformat(), "to": end.isoformat(), "items": items}
    if kind == "sources":
        created = dict(
            (
                await s.execute(
                    select(TalentRecord.primary_source, func.count())
                    .where(TalentRecord.created_at.between(start, end))
                    .group_by(TalentRecord.primary_source)
                )
            ).all()
        )
        positive = dict(
            (
                await s.execute(
                    select(TalentRecord.primary_source, func.count())
                    .join(Reply, Reply.talent_id == TalentRecord.id)
                    .where(
                        Reply.received_at.between(start, end),
                        func.coalesce(Reply.human_override, Reply.class_) == ReplyClass.INTERESTED,
                    )
                    .group_by(TalentRecord.primary_source)
                )
            ).all()
        )
        keys = sorted(set(created) | set(positive))
        return {
            "kind": kind,
            "from": start.isoformat(),
            "to": end.isoformat(),
            "items": [
                {
                    "source": k,
                    "records": int(created.get(k, 0)),
                    "positive_replies": int(positive.get(k, 0)),
                }
                for k in keys
            ],
        }
    if kind == "pools":
        return {
            "kind": kind,
            "from": start.isoformat(),
            "to": end.isoformat(),
            **await _pool_funnel(ctx, start, end),
        }
    if kind == "team":
        members = await org_members(ctx.services, ctx.org_id)
        current = now()
        overdue = dict(
            (
                await s.execute(
                    select(Task.assignee_id, func.count())
                    .where(Task.status == TaskStatus.OPEN, Task.due_at < current)
                    .group_by(Task.assignee_id)
                )
            ).all()
        )
        campaigns = dict(
            (
                await s.execute(
                    select(Campaign.owner_id, func.count())
                    .where(Campaign.created_at.between(start, end))
                    .group_by(Campaign.owner_id)
                )
            ).all()
        )
        added = dict(
            (
                await s.execute(
                    select(Provenance.created_by, func.count())
                    .where(
                        Provenance.created_at.between(start, end),
                        Provenance.created_by.is_not(None),
                    )
                    .group_by(Provenance.created_by)
                )
            ).all()
        )
        actions = dict(
            (
                await s.execute(
                    select(AuditEntry.actor_id, func.count())
                    .where(AuditEntry.at.between(start, end))
                    .group_by(AuditEntry.actor_id)
                )
            ).all()
        )
        interested = (
            await s.execute(
                select(Reply.assignee_id, Reply.received_at, Reply.id).where(
                    Reply.received_at.between(start, end),
                    func.coalesce(Reply.human_override, Reply.class_) == ReplyClass.INTERESTED,
                )
            )
        ).all()
        done = dict(
            (
                await s.execute(
                    select(Task.source_ref, Task.completed_at).where(
                        Task.source_ref.in_([r.id for r in interested]),
                        Task.completed_at.is_not(None),
                    )
                )
            ).all()
        )
        response: dict[str, list[float]] = {}
        for assignee, received, rid in interested:
            finished = done.get(rid)
            if finished is not None and assignee:
                response.setdefault(assignee, []).append(
                    (finished - received).total_seconds() / 3600
                )
        items = []
        for m in members:
            uid = m["user_id"]
            if not ctx.can(Action.REPORTS) and uid != ctx.user_id:
                continue
            hours = response.get(uid, [])
            items.append(
                {
                    "user_id": uid,
                    "name": m.get("name"),
                    "role": m.get("role"),
                    "actions": int(actions.get(uid, 0)),
                    "campaigns": int(campaigns.get(uid, 0)),
                    "records_added": int(added.get(uid, 0)),
                    "overdue_tasks": int(overdue.get(uid, 0)),
                    "avg_hours_to_interested": round(sum(hours) / len(hours), 1) if hours else None,
                }
            )
        return {"kind": kind, "from": start.isoformat(), "to": end.isoformat(), "items": items}
    raise Problem(404, "not-found", detail="unknown report")


async def create_export(ctx: Ctx, body: ExportIn) -> ExportOut:
    ctx.require(Action.EXPORT)
    if "ahanroba.exports:write" not in ctx.principal.scopes:
        raise Problem(403, "insufficient-scope", required_scope="ahanroba.exports:write")
    ctx.services.storage.require_public()
    day = now() - timedelta(days=1)
    jobs_today = (
        await ctx.session.scalar(
            select(func.count()).select_from(ExportJob).where(ExportJob.created_at >= day)
        )
        or 0
    )
    rows_today = (
        await ctx.session.scalar(
            select(func.coalesce(func.sum(ExportJob.row_count), 0)).where(
                ExportJob.created_at >= day
            )
        )
        or 0
    )
    settings, _ = await org_settings(ctx.session, ctx.org_id)
    if jobs_today >= EXPORT_PER_DAY:
        raise Problem(429, "export-limit", detail=f"{EXPORT_PER_DAY} exports per day")
    ids = list(body.talent_ids)
    if body.pool_id:
        refs = (
            await ctx.session.scalars(
                select(PoolMembership.talent_ref).where(PoolMembership.pool_id == body.pool_id)
            )
        ).all()
        ids.extend(r for r in refs if r.startswith("tal_"))
    ids = [i for i in dict.fromkeys(ids) if i.startswith("tal_")]
    if not ids:
        raise Problem(
            409, "invalid-state", detail="nothing to export; network results are never exported"
        )
    if int(rows_today) + len(ids) > settings.export_daily_records:
        raise Problem(
            429, "export-limit", detail=f"at most {settings.export_daily_records} records per day"
        )
    members = await org_members(ctx.services, ctx.org_id)
    who = next((m.get("name") for m in members if m["user_id"] == ctx.user_id), ctx.user_id)
    job = ExportJob(
        id=new_id("exp"),
        tenant_id=ctx.org_id,
        requested_by=ctx.user_id,
        filters={"talent_ids": ids, "include_contacts": body.include_contacts},
        status=str(JobStatus.PENDING),
        row_count=len(ids),
        watermark=f"Exported for {who} ({ctx.user_id}) at {now().isoformat()} — Ahanroba, confidential",
    )
    ctx.session.add(job)
    emit(
        ctx.session,
        "ahanroba.export.requested",
        {"export_id": job.id, "tenant_id": ctx.org_id},
        tenant_id=ctx.org_id,
        key=job.id,
        topic=Topics.INT_EXPORTS,
    )
    audit(
        ctx.session,
        ctx.org_id,
        ctx.user_id,
        "export.requested",
        job.id,
        rows=len(ids),
        contacts=body.include_contacts,
    )
    await ctx.session.flush()
    await ctx.session.refresh(job)
    return ExportOut.model_validate(job)


async def run_export(services: Services, session: AsyncSession, job: ExportJob) -> None:
    ids = list(job.filters.get("talent_ids", []))
    include_contacts = bool(job.filters.get("include_contacts"))
    from ahanroba_api.models import ContactPoint

    records = (await session.scalars(select(TalentRecord).where(TalentRecord.id.in_(ids)))).all()
    contacts: dict[str, dict[str, str]] = {}
    if include_contacts:
        for cp in (
            await session.scalars(select(ContactPoint).where(ContactPoint.talent_id.in_(ids)))
        ).all():
            contacts.setdefault(cp.talent_id, {})[cp.type] = services.cipher.decrypt(
                job.tenant_id, cp.value_encrypted
            )
    header = [
        "id",
        "name_fa",
        "name_en",
        "headline",
        "city",
        "experience_years",
        "skills",
        "status",
        "primary_source",
        "primary_basis",
    ]
    if include_contacts:
        header += ["email", "phone"]
    rows = [
        {
            "id": r.id,
            "name_fa": r.name_fa,
            "name_en": r.name_en,
            "headline": r.headline,
            "city": r.location,
            "experience_years": r.experience_years,
            "skills": "|".join(r.skills or []),
            "status": r.status,
            "primary_source": r.primary_source,
            "primary_basis": r.primary_basis,
            **contacts.get(r.id, {}),
        }
        for r in records
    ]
    key = f"tenants/{job.tenant_id}/exports/{job.id}.csv"
    await services.storage.put(key, compliance.csv_bytes(rows, header, job.watermark), "text/csv")
    job.file_key = key
    job.row_count = len(rows)
    job.status = str(JobStatus.COMPLETED)
    job.expires_at = now() + EXPORT_TTL


async def get_export(ctx: Ctx, export_id: str) -> ExportOut:
    ctx.require(Action.EXPORT)
    job = await ctx.session.get(ExportJob, export_id)
    if job is None:
        raise Problem(404, "not-found")
    out = ExportOut.model_validate(job)
    if job.file_key and job.expires_at and job.expires_at > now():
        out.url = ctx.services.storage.presign_get(
            job.file_key,
            expires=int((job.expires_at - now()).total_seconds()),
            filename=f"{job.id}.csv",
        )
        audit(ctx.session, ctx.org_id, ctx.user_id, "export.downloaded", job.id)
    return out


async def get_org_settings(ctx: Ctx) -> tuple[OrgSettings, int]:
    ctx.require(Action.SETTINGS)
    return await org_settings(ctx.session, ctx.org_id)


def _first_error(exc: ValueError) -> str:
    if isinstance(exc, ValidationError) and exc.errors():
        return str(exc.errors()[0]["msg"])
    return str(exc)


async def patch_org_settings(
    ctx: Ctx, patch: OrgSettingsPatch, if_match: str
) -> tuple[OrgSettings, int]:
    ctx.require(Action.SETTINGS)
    current, version = await org_settings(ctx.session, ctx.org_id)
    check_if_match(if_match, version)
    try:
        updated = apply_patch(current, patch)
    except ValueError as exc:
        raise Problem(409, "settings-conflict", detail=_first_error(exc)) from exc
    row = await ctx.session.scalar(
        select(OrgSettingsRow).where(OrgSettingsRow.tenant_id == ctx.org_id)
    )
    if row is None:
        row = OrgSettingsRow(
            id=ctx.org_id, tenant_id=ctx.org_id, settings=updated.model_dump(), version=2
        )
        ctx.session.add(row)
    else:
        row.settings = updated.model_dump()
        row.version += 1
    audit(
        ctx.session,
        ctx.org_id,
        ctx.user_id,
        "settings.updated",
        None,
        keys=sorted(patch.model_fields_set),
    )
    await ctx.session.flush()
    return updated, row.version


async def patch_user_settings(ctx: Ctx, patch: UserSettingsPatch) -> tuple[UserSettings, int]:
    current, _ = await user_settings(ctx.session, ctx.org_id, ctx.user_id)
    try:
        updated = apply_user_patch(current, patch)
    except ValueError as exc:
        raise Problem(409, "settings-conflict", detail=_first_error(exc)) from exc
    row = await ctx.session.scalar(
        select(UserSettingsRow).where(
            UserSettingsRow.tenant_id == ctx.org_id, UserSettingsRow.user_id == ctx.user_id
        )
    )
    if row is None:
        row = UserSettingsRow(
            tenant_id=ctx.org_id, user_id=ctx.user_id, settings=updated.model_dump(), version=2
        )
        ctx.session.add(row)
    else:
        row.settings = updated.model_dump()
        row.version += 1
    await ctx.session.flush()
    return updated, row.version


async def me(ctx: Ctx) -> MeOut:
    members = await org_members(ctx.services, ctx.org_id)
    member = next((m for m in members if m["user_id"] == ctx.user_id), {})
    try:
        org = await ctx.services.platform.org(ctx.org_id)
    except CoreError, CoreUnavailable:
        org = {}
    settings, _ = await user_settings(ctx.session, ctx.org_id, ctx.user_id)
    shared_org_id = None
    if ctx.can(Action.VIEW_RECORDS):
        workspace, _ = await org_settings(ctx.session, ctx.org_id)
        shared_org_id = ctx.org_id if ctx.services.settings.one_core else workspace.kadr_org_id
    return MeOut(
        shared_org_id=shared_org_id,
        user_id=ctx.user_id,
        org_id=ctx.org_id,
        org_name=org.get("name_en" if ctx.lang == "en" else "name") or org.get("name"),
        role=str(ctx.role),
        name=member.get("name_en" if ctx.lang == "en" else "name") or member.get("name"),
        permissions=sorted(str(a) for a, roles in MATRIX.items() if ctx.role in roles),
        settings=settings.model_dump(),
        plan=org.get("plan"),
    )


async def members(ctx: Ctx) -> list[MemberInfo]:
    return [
        MemberInfo(
            user_id=m["user_id"],
            name=m.get("name", ""),
            name_en=m.get("name_en"),
            title=m.get("title"),
            role=m.get("role", "viewer"),
        )
        for m in await org_members(ctx.services, ctx.org_id)
    ]


async def usage(ctx: Ctx) -> dict[str, Any]:
    ent = await entitlements(ctx.services, ctx.org_id)
    unavailable = bool(ent.get("plan_unavailable"))
    s = ctx.session
    month = now().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    records = (
        await s.scalar(
            select(func.count()).select_from(TalentRecord).where(TalentRecord.merged_into.is_(None))
        )
        or 0
    )
    views = (
        await s.scalar(
            select(func.count())
            .select_from(NetworkView)
            .where(
                NetworkView.tenant_id == ctx.org_id,
                NetworkView.charged.is_(True),
                NetworkView.viewed_at >= month,
            )
        )
        or 0
    )
    requests = (
        await s.scalar(
            select(func.count())
            .select_from(NetworkContactRequest)
            .where(
                NetworkContactRequest.tenant_id == ctx.org_id,
                NetworkContactRequest.created_at >= month,
            )
        )
        or 0
    )
    emails = (
        await s.scalar(
            select(func.count())
            .select_from(OutboundMessage)
            .where(
                OutboundMessage.channel == "email",
                OutboundMessage.kind == "campaign",
                OutboundMessage.at >= month,
            )
        )
        or 0
    )
    sms = (
        await s.scalar(
            select(func.count())
            .select_from(OutboundMessage)
            .where(OutboundMessage.channel == "sms", OutboundMessage.at >= month)
        )
        or 0
    )
    active = (
        await s.scalar(
            select(func.count())
            .select_from(Campaign)
            .where(Campaign.status.in_([CampaignStatus.RUNNING, CampaignStatus.PENDING_APPROVAL]))
        )
        or 0
    )
    missions = (
        await s.scalar(
            select(func.count())
            .select_from(SourcingMission)
            .where(SourcingMission.created_at >= month)
        )
        or 0
    )
    alerts = (
        await s.scalar(
            select(func.count())
            .select_from(SavedSearch)
            .where(SavedSearch.tenant_id == ctx.org_id, SavedSearch.alert != "none")
        )
        or 0
    )

    def q(key: str, used: int, reserved: int = 0) -> dict[str, Any]:
        configured = configured_limit(ent, key)
        builtin = configured is None and not unavailable and key in USAGE_DEFAULTS
        limit = USAGE_DEFAULTS[key] if builtin else configured
        return {
            "used": int(used),
            "limit": limit,
            "builtin": builtin,
            "reserved": reserved,
            "ratio": round((used + reserved) / limit, 3) if limit else None,
        }

    return {
        "plan": ent.get("plan"),
        "plan_unavailable": unavailable,
        "self_service": bool(ent.get("self_service")),
        "seats": None if unavailable else ent.get("seats"),
        "records": q("ahanroba:records", records, await pending_records(s, ctx.org_id)),
        "network_views": q("ahanroba:network_views_per_month", views),
        "network_requests": q("ahanroba:network_requests_per_month", requests),
        "campaign_emails": q(
            "ahanroba:campaign_emails_per_month", emails, await pending_emails(s, ctx.org_id)
        ),
        "active_campaigns": q("ahanroba:active_campaigns", active),
        "missions": q("ahanroba:missions_per_month", missions),
        "saved_search_alerts": q("ahanroba:saved_search_alerts", alerts),
        "sms_segments": {"used": int(sms), "limit": None, "ratio": None, "metered": True},
    }


async def approvals(ctx: Ctx, status: str | None) -> list[ApprovalOut]:
    if ctx.principal.token is None:
        return []
    try:
        items = await ctx.services.platform.list_approvals(
            org_id=ctx.org_id, token=ctx.principal.token, status=status
        )
    except (CoreError, CoreUnavailable) as exc:
        raise Problem(503, "core-unavailable") from exc
    return [
        ApprovalOut(
            approval_id=a["approval_id"],
            kind=a.get("kind"),
            subject_ref=a.get("subject_ref"),
            title=a.get("title"),
            summary=a.get("summary"),
            payload=a.get("payload", {}),
            status=a.get("status", "pending"),
            requested_by=a.get("requested_by"),
            created_at=str(a.get("created_at", "")),
            can_decide=a.get("status") == "pending"
            and (not a.get("approver_ids") or ctx.user_id in a.get("approver_ids", [])),
        )
        for a in items
    ]


async def decide_approval(
    ctx: Ctx, approval_id: str, decision: str, note: str | None
) -> dict[str, Any]:
    ctx.require_person()
    if ctx.principal.token is None:
        raise Problem(401, "unauthenticated")
    try:
        result = await ctx.services.platform.decide_approval(
            approval_id, decision, note, org_id=ctx.org_id, token=ctx.principal.token
        )
    except CoreError as exc:
        status = exc.status if exc.status in {403, 404, 409, 422} else 503
        raise Problem(
            status,
            "forbidden"
            if status == 403
            else (
                "not-found"
                if status == 404
                else ("conflict" if status == 409 else "validation-error")
            ),
        ) from exc
    except CoreUnavailable as exc:
        raise Problem(503, "core-unavailable") from exc
    audit(ctx.session, ctx.org_id, ctx.user_id, f"approval.{decision}", approval_id)
    return result


async def abuse_signals(services: Services, session: AsyncSession) -> list[dict[str, Any]]:
    senders = (
        await session.scalars(
            select(Sender).where(
                (Sender.unsub_rate_7d > 0.01)
                | (Sender.complaint_rate_7d > 0.0005)
                | (Sender.health != "ok")
            )
        )
    ).all()
    views = (
        await session.execute(
            select(NetworkView.tenant_id, NetworkView.user_id, func.count())
            .where(NetworkView.viewed_at >= now() - timedelta(hours=24))
            .group_by(NetworkView.tenant_id, NetworkView.user_id)
            .having(func.count() > 200)
        )
    ).all()
    out: list[dict[str, Any]] = [
        {
            "kind": "sender",
            "tenant_id": s.tenant_id,
            "sender_id": s.id,
            "health": s.health,
            "unsub_rate_7d": s.unsub_rate_7d,
            "complaint_rate_7d": s.complaint_rate_7d,
            "sent_7d": s.sent_7d,
        }
        for s in senders
    ]
    out.extend(
        {"kind": "mass_view", "tenant_id": t, "user_id": u, "views_24h": int(n)}
        for t, u, n in views
    )
    return out


async def suspend(
    services: Services, session: AsyncSession, tenant_id: str, actor: str, reason: str
) -> dict[str, Any]:
    existing = await session.scalar(
        select(OutreachSuspension).where(
            OutreachSuspension.tenant_id == tenant_id, OutreachSuspension.lifted_at.is_(None)
        )
    )
    if existing:
        return {"id": existing.id, "status": "already_suspended"}
    row = OutreachSuspension(id=new_id("sus"), tenant_id=tenant_id, reason=reason, created_by=actor)
    session.add(row)
    running = (
        await session.scalars(
            select(Campaign).where(
                Campaign.tenant_id == tenant_id, Campaign.status == CampaignStatus.RUNNING
            )
        )
    ).all()
    for c in running:
        await lifecycle.pause(services, session, tenant_id, c, PauseReason.OUTREACH_SUSPENDED)
    notify(
        session,
        tenant_id,
        await admin_ids(services, tenant_id),
        "outreach_suspended",
        params={"reason": reason},
        link="/campaigns",
    )
    audit(session, tenant_id, actor, "ops.outreach_suspended", tenant_id, reason=reason)
    return {"id": row.id, "status": "suspended", "paused_campaigns": len(running)}


async def lift(
    services: Services, session: AsyncSession, tenant_id: str, actor: str
) -> dict[str, Any]:
    row = await session.scalar(
        select(OutreachSuspension).where(
            OutreachSuspension.tenant_id == tenant_id, OutreachSuspension.lifted_at.is_(None)
        )
    )
    if row is None:
        raise Problem(404, "not-found")
    if row.lift_requested_by is None:
        row.lift_requested_by = actor
        return {"id": row.id, "status": "awaiting_second_approver"}
    if actor == row.lift_requested_by:
        raise Problem(409, "conflict", detail="a second, different person must confirm")
    row.lifted_by = actor
    row.lifted_at = now()
    notify(
        session,
        tenant_id,
        await admin_ids(services, tenant_id),
        "outreach_lifted",
        link="/campaigns",
    )
    audit(session, tenant_id, actor, "ops.outreach_lifted", tenant_id)
    return {"id": row.id, "status": "lifted"}


def etag(version: int) -> str:
    return etag_for(version)
