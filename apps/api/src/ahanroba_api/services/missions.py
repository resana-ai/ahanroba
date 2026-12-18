from collections import Counter
from typing import Any

import structlog
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ahanroba_api.context import Ctx
from ahanroba_api.db import one_at_a_time
from ahanroba_api.domain.enums import Decision, MissionStatus
from ahanroba_api.domain.records import preferred_name
from ahanroba_api.domain.roles import Action
from ahanroba_api.models import MissionTemplate, ShortlistItem, SourcingMission, TalentRecord
from ahanroba_api.schemas.work import (
    BriefConfirmIn,
    BulkDecisionIn,
    CampaignOut,
    DecisionIn,
    MissionIn,
    MissionOut,
    MissionTemplateIn,
    MissionTemplateOut,
    ShortlistItemOut,
)
from ahanroba_api.services import match_review, talent
from ahanroba_api.services import pools as pools_svc
from ahanroba_api.services.core import audit, emit, entitlement, now
from ahanroba_common.errors import Problem
from ahanroba_common.events import Topics
from ahanroba_common.ids import new_id
from ahanroba_common.mission_retry import retry_mode
from ahanroba_common.pagination import Page, decode_cursor, encode_cursor
from ahanroba_common.platform import CoreError, CoreUnavailable
from ahanroba_common.sensitive import detect_sensitive_terms

log = structlog.get_logger()

ACTIVE = {
    MissionStatus.DRAFT,
    MissionStatus.BRIEF_PENDING,
    MissionStatus.RUNNING,
    MissionStatus.PAUSED,
}
DECIDABLE = {
    MissionStatus.SHORTLIST_READY,
    MissionStatus.BUDGET_EXHAUSTED,
    MissionStatus.CANCELLED,
    MissionStatus.COMPLETED,
}


async def _counts(ctx: Ctx, mission_id: str) -> dict[str, int]:
    rows = (
        await ctx.session.execute(
            select(ShortlistItem.decision, func.count())
            .where(ShortlistItem.mission_id == mission_id)
            .group_by(ShortlistItem.decision)
        )
    ).all()
    return {str(k): int(v) for k, v in rows}


async def to_out(ctx: Ctx, m: SourcingMission) -> MissionOut:
    return MissionOut(
        id=m.id,
        title=m.title,
        brief=m.brief,
        must_have=list(m.must_have or []),
        nice_to_have=list(m.nice_to_have or []),
        sources=list(m.sources or []),
        off_limits=list(m.off_limits or []),
        target_count=m.target_count,
        budget=m.budget or {},
        status=m.status,
        status_reason=m.status_reason,
        retry_mode=retry_mode(m.status_reason, m.brief_preview)
        if m.status == MissionStatus.PAUSED
        else None,
        progress=m.progress or {},
        brief_preview=m.brief_preview,
        pool_id=m.pool_id,
        agent_run_ref=m.agent_run_ref,
        approval_request_id=m.approval_request_id,
        created_by=m.created_by,
        created_at=m.created_at,
        completed_at=m.completed_at,
        shortlist_counts=await _counts(ctx, m.id),
        version=m.version,
    )


async def load(ctx: Ctx, mission_id: str, *, for_update: bool = False) -> SourcingMission:
    ctx.require(Action.MISSIONS)
    stmt = select(SourcingMission).where(SourcingMission.id == mission_id)
    if for_update:
        stmt = stmt.with_for_update(key_share=True)
    m = await ctx.session.scalar(stmt)
    if m is None:
        raise Problem(404, "not-found")
    return m


async def list_missions(
    ctx: Ctx, status: str | None, limit: int, cursor: str | None
) -> Page[MissionOut]:
    ctx.require(Action.MISSIONS)
    stmt = select(SourcingMission)
    if status:
        stmt = stmt.where(SourcingMission.status == status)
    if cursor:
        stmt = stmt.where(SourcingMission.id < str(decode_cursor(cursor)[0]))
    rows = (
        await ctx.session.scalars(stmt.order_by(SourcingMission.id.desc()).limit(limit + 1))
    ).all()
    return Page(
        items=[await to_out(ctx, m) for m in rows[:limit]],
        next_cursor=encode_cursor(rows[limit - 1].id) if len(rows) > limit else None,
    )


async def create(ctx: Ctx, body: MissionIn) -> MissionOut:
    ctx.require(Action.MISSIONS)
    rejected = [r for r in [*body.must_have, *body.nice_to_have] if detect_sensitive_terms(r)]
    if rejected or detect_sensitive_terms(body.brief):
        raise Problem(
            422,
            "sensitive-filter-rejected",
            detail="Missions never use sensitive attributes",
            rejected=rejected or ["brief"],
        )
    month_start = now().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    await one_at_a_time(ctx.session, f"ahanroba-missions:{ctx.org_id}")
    quota = await entitlement(ctx.services, ctx.org_id, "ahanroba:missions_per_month")
    used = await ctx.session.scalar(
        select(func.count())
        .select_from(SourcingMission)
        .where(SourcingMission.created_at >= month_start)
    )
    if int(used or 0) >= quota:
        raise Problem(402, "quota-exceeded", detail=f"{quota} missions per month on this plan")
    mid = new_id("mis")
    title = body.title or body.brief.split("\n")[0][:80]
    pool_id = await pools_svc.ensure_mission_pool(ctx, mid, title)
    m = SourcingMission(
        id=mid,
        tenant_id=ctx.org_id,
        created_by=ctx.user_id,
        title=title,
        brief=body.brief,
        must_have=body.must_have,
        nice_to_have=body.nice_to_have,
        sources=list(dict.fromkeys(body.sources)) or ["own"],
        off_limits=body.off_limits,
        target_count=body.target_count,
        budget=body.budget.model_dump(),
        status=str(MissionStatus.DRAFT),
        progress={"assessed": 0, "excluded": 0, "shortlisted": 0, "excluded_by_reason": {}},
        pool_id=pool_id,
    )
    ctx.session.add(m)
    await ctx.session.flush()
    emit(
        ctx.session,
        "ahanroba.mission.plan",
        {"mission_id": mid, "tenant_id": ctx.org_id, "user_id": ctx.user_id},
        tenant_id=ctx.org_id,
        key=mid,
        topic=Topics.INT_MISSIONS,
    )
    audit(ctx.session, ctx.org_id, ctx.user_id, "mission.created", mid)
    await ctx.session.refresh(m)
    return await to_out(ctx, m)


async def _settle_brief_request(ctx: Ctx, m: SourcingMission, decision: str) -> None:
    """Close the brief's request in Core's approval inbox when the recruiter answered here.

    Only a person's own token decides; Core answers 409 when it was already decided there.
    """
    approval_id = (m.brief_preview or {}).get("approval_id")
    if not approval_id or ctx.principal.token is None:
        return
    try:
        await ctx.services.platform.decide_approval(
            str(approval_id), decision, None, org_id=ctx.org_id, token=ctx.principal.token
        )
    except CoreError, CoreUnavailable:
        log.info("brief_request_left_open", mission_id=m.id, decision=decision)


async def confirm_brief(ctx: Ctx, mission_id: str, body: BriefConfirmIn) -> MissionOut:
    ctx.require_person()
    m = await load(ctx, mission_id, for_update=True)
    if m.status != MissionStatus.BRIEF_PENDING:
        raise Problem(409, "invalid-state", status_now=m.status)
    preview = dict(m.brief_preview or {})
    if body.requirements is not None:
        bad = [
            r.get("text", "")
            for r in body.requirements
            if detect_sensitive_terms(r.get("text", ""))
        ]
        if bad:
            raise Problem(422, "sensitive-filter-rejected", rejected=bad)
        preview["requirements"] = body.requirements
    if body.queries is not None:
        bad = [q for q in body.queries if detect_sensitive_terms(q)]
        if bad:
            raise Problem(422, "sensitive-filter-rejected", rejected=bad)
        preview["queries"] = body.queries
    preview["confirmed_by"] = ctx.user_id
    preview["confirmed_at"] = now().isoformat()
    m.brief_preview = preview
    m.status = str(MissionStatus.RUNNING)
    m.status_reason = None
    m.bump()
    emit(
        ctx.session,
        "ahanroba.mission.run",
        {"mission_id": m.id, "tenant_id": ctx.org_id, "user_id": ctx.user_id},
        tenant_id=ctx.org_id,
        key=m.id,
        topic=Topics.INT_MISSIONS,
    )
    audit(ctx.session, ctx.org_id, ctx.user_id, "mission.brief_confirmed", m.id)
    await _settle_brief_request(ctx, m, "approved")
    return await to_out(ctx, m)


async def cancel(ctx: Ctx, mission_id: str) -> MissionOut:
    m = await load(ctx, mission_id, for_update=True)
    if m.status not in ACTIVE:
        raise Problem(409, "invalid-state", status_now=m.status)
    brief_pending = m.status == MissionStatus.BRIEF_PENDING
    m.status = str(MissionStatus.CANCELLED)
    m.status_reason = "cancelled_by_recruiter"
    m.bump()
    emit(
        ctx.session,
        "ahanroba.mission.cancel",
        {"mission_id": m.id, "tenant_id": ctx.org_id},
        tenant_id=ctx.org_id,
        key=m.id,
        topic=Topics.INT_MISSIONS,
    )
    audit(ctx.session, ctx.org_id, ctx.user_id, "mission.cancelled", m.id)
    if brief_pending:
        await _settle_brief_request(ctx, m, "rejected")
    return await to_out(ctx, m)


async def shortlist(
    ctx: Ctx, mission_id: str, decision: str | None, limit: int, cursor: str | None
) -> Page[ShortlistItemOut]:
    mission = await load(ctx, mission_id)
    stmt = select(ShortlistItem).where(ShortlistItem.mission_id == mission_id)
    if decision:
        stmt = stmt.where(ShortlistItem.decision == decision)
    if cursor:
        stmt = stmt.where(ShortlistItem.rank > int(decode_cursor(cursor)[0]))
    rows = (await ctx.session.scalars(stmt.order_by(ShortlistItem.rank).limit(limit + 1))).all()
    own = [i.talent_ref for i in rows if i.talent_ref and i.talent_ref.startswith("tal_")]
    blocked = await talent.off_limits_names(ctx.session) + mission.off_limits
    records = {
        r.id: r
        for r in (
            await ctx.session.scalars(select(TalentRecord).where(TalentRecord.id.in_(own)))
        ).all()
        if ctx.can(Action.VIEW_RECORDS) and match_review.permitted(r, blocked)
    }
    must, nice = match_review.requirements(mission)
    items = []
    for i in rows[:limit]:
        record = records.get(i.talent_ref or "")
        visible = record is not None or i.source == "network"
        evidence: list[dict[str, Any]] = []
        reasons: list[dict[str, Any]] = []
        gaps = i.gaps if visible else []
        if record:
            checked = match_review.evaluate(must, nice, match_review.facts(record, local=True))
            evidence = [p.model_dump() for p in checked.evidence]
            gaps = checked.missing
            reasons = [{"text": p.requirement, "evidence_field": p.field} for p in checked.evidence]
        # Fresh network evidence requires a metered profile view. Never echo arbitrary agent data.
        items.append(
            ShortlistItemOut(
                id=i.id,
                talent_ref=i.talent_ref if visible else None,
                source=i.source,
                rank=i.rank,
                score=i.score,
                display_name=preferred_name(record.name_fa, record.name_en, ctx.lang)
                if record
                else None,
                headline=record.headline if record else (i.headline if visible else None),
                reasons=reasons,
                gaps=gaps,
                evidence=evidence,
                contactability=i.contactability if visible else {},
                freshness=i.freshness if visible else None,
                draft_message=i.draft_message if visible else None,
                edited_message=i.edited_message if visible else None,
                decision=i.decision,
            )
        )
    return Page(
        items=items, next_cursor=encode_cursor(rows[limit - 1].rank) if len(rows) > limit else None
    )


async def _maybe_complete(ctx: Ctx, m: SourcingMission) -> None:
    pending = await ctx.session.scalar(
        select(func.count())
        .select_from(ShortlistItem)
        .where(ShortlistItem.mission_id == m.id, ShortlistItem.decision == Decision.PENDING)
    )
    if not pending and m.status in {MissionStatus.SHORTLIST_READY, MissionStatus.BUDGET_EXHAUSTED}:
        m.status = str(MissionStatus.COMPLETED)
        m.completed_at = now()
        m.bump()


async def decide(ctx: Ctx, mission_id: str, item_id: str, body: DecisionIn) -> ShortlistItemOut:
    ctx.require_person()
    m = await load(ctx, mission_id, for_update=True)
    if m.status not in DECIDABLE:
        raise Problem(409, "invalid-state", detail="the shortlist is not ready yet")
    item = await ctx.session.get(ShortlistItem, item_id)
    if item is None or item.mission_id != mission_id:
        raise Problem(404, "not-found")
    if body.decision == "edited":
        if not body.edited_message:
            raise Problem(422, "validation-error", detail="edited_message is required")
        if detect_sensitive_terms(body.edited_message):
            raise Problem(
                422, "template-lint-failed", detail="the message mentions a sensitive attribute"
            )
        item.edited_message = body.edited_message
    item.decision = body.decision
    item.decided_by = ctx.user_id
    item.decided_at = now()
    await ctx.session.flush()
    await _maybe_complete(ctx, m)
    audit(
        ctx.session, ctx.org_id, ctx.user_id, "shortlist.decided", item_id, decision=body.decision
    )
    page = await shortlist(ctx, mission_id, None, 100, None)
    return next(x for x in page.items if x.id == item_id)


async def bulk_decide(ctx: Ctx, mission_id: str, body: BulkDecisionIn) -> dict[str, int]:
    ctx.require_person()
    m = await load(ctx, mission_id, for_update=True)
    if m.status not in DECIDABLE:
        raise Problem(409, "invalid-state", detail="the shortlist is not ready yet")
    items = (
        await ctx.session.scalars(
            select(ShortlistItem).where(
                ShortlistItem.mission_id == mission_id, ShortlistItem.id.in_(body.item_ids)
            )
        )
    ).all()
    for item in items:
        item.decision = body.decision
        item.decided_by = ctx.user_id
        item.decided_at = now()
    await ctx.session.flush()
    await _maybe_complete(ctx, m)
    audit(
        ctx.session,
        ctx.org_id,
        ctx.user_id,
        "shortlist.bulk_decided",
        mission_id,
        decision=body.decision,
        count=len(items),
    )
    return dict(Counter(i.decision for i in items))


async def campaign_from(ctx: Ctx, mission_id: str) -> CampaignOut:
    m = await load(ctx, mission_id)
    from ahanroba_api.campaigns.service import from_mission

    return await from_mission(ctx, m)


async def list_templates(ctx: Ctx) -> list[MissionTemplateOut]:
    ctx.require(Action.MISSIONS)
    rows = await ctx.session.scalars(
        select(MissionTemplate).order_by(MissionTemplate.created_at.desc())
    )
    return [MissionTemplateOut.model_validate(t) for t in rows.all()]


async def create_template(ctx: Ctx, body: MissionTemplateIn) -> MissionTemplateOut:
    ctx.require(Action.MISSIONS)
    t = MissionTemplate(
        id=new_id("mtp"), tenant_id=ctx.org_id, created_by=ctx.user_id, **body.model_dump()
    )
    ctx.session.add(t)
    await ctx.session.flush()
    await ctx.session.refresh(t)
    return MissionTemplateOut.model_validate(t)


async def on_approval(session: AsyncSession, tenant_id: str, data: dict[str, Any]) -> None:
    kind = data.get("kind")
    if kind not in {"mission_brief", "shortlist_review"}:
        return
    m = await session.scalar(
        select(SourcingMission)
        .where(SourcingMission.id == data.get("subject_ref"))
        .with_for_update(key_share=True)
    )
    if m is None:
        return
    approved = data.get("decision") == "approved"
    if kind == "mission_brief" and m.status == MissionStatus.BRIEF_PENDING:
        if approved:
            m.status = str(MissionStatus.RUNNING)
            m.brief_preview = {
                **(m.brief_preview or {}),
                "confirmed_by": data.get("decided_by"),
                "confirmed_at": now().isoformat(),
            }
            emit(
                session,
                "ahanroba.mission.run",
                {"mission_id": m.id, "tenant_id": tenant_id, "user_id": m.created_by},
                tenant_id=tenant_id,
                key=m.id,
                topic=Topics.INT_MISSIONS,
            )
        else:
            m.status = str(MissionStatus.CANCELLED)
            m.status_reason = "brief_rejected"
            emit(
                session,
                "ahanroba.mission.cancel",
                {"mission_id": m.id, "tenant_id": tenant_id},
                tenant_id=tenant_id,
                key=m.id,
                topic=Topics.INT_MISSIONS,
            )
        m.bump()
        audit(
            session,
            tenant_id,
            data.get("decided_by"),
            f"mission.brief_{'approved' if approved else 'rejected'}",
            m.id,
        )
    elif (
        kind == "shortlist_review"
        and approved
        and m.status in {MissionStatus.SHORTLIST_READY, MissionStatus.BUDGET_EXHAUSTED}
    ):
        m.status = str(MissionStatus.COMPLETED)
        m.completed_at = now()
        m.bump()
        audit(session, tenant_id, data.get("decided_by"), "mission.shortlist_approved", m.id)
