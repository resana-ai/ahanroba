from collections import Counter
from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy import update as sql_update
from sqlalchemy.ext.asyncio import AsyncSession

from ahanroba_api.campaigns import messages as msg
from ahanroba_api.campaigns.capacity import check_capacity
from ahanroba_api.context import Ctx
from ahanroba_api.domain.audience import (
    Candidate,
    channel_for,
    exclusion_reason,
    in_kadr,
    summarize,
)
from ahanroba_api.domain.enums import (
    CampaignGoal,
    CampaignStatus,
    Channel,
    Decision,
    EnrollmentState,
    ReplyClass,
    SenderHealth,
    TemplateKind,
)
from ahanroba_api.domain.records import matches_off_limits, preferred_name
from ahanroba_api.domain.roles import Action, campaign_approvers
from ahanroba_api.http import check_if_match
from ahanroba_api.models import (
    Campaign,
    CampaignStep,
    Enrollment,
    MessageTemplate,
    OutboundMessage,
    PoolMembership,
    Reply,
    Sender,
    ShortlistItem,
    SourcingMission,
    TalentRecord,
)
from ahanroba_api.schemas.common import Money
from ahanroba_api.schemas.work import (
    AudienceSummary,
    CampaignIn,
    CampaignOut,
    CampaignPatch,
    CampaignStats,
    EnrollmentOut,
    ExcludedPerson,
    LaunchIn,
    LaunchOut,
    PersonalLineIn,
    PreviewOut,
    SampleMessage,
    StepOut,
    StepsIn,
)
from ahanroba_api.services import contactability as cty
from ahanroba_api.services import talent as talent_svc
from ahanroba_api.services.core import (
    admin_ids,
    audit,
    entitlement,
    notify,
    now,
    org_locale,
    org_settings,
    org_text,
    require_outreach_allowed,
    user_settings,
)
from ahanroba_api.services.text_search import matches
from ahanroba_common.errors import Problem
from ahanroba_common.ids import new_id
from ahanroba_common.pagination import Page, decode_cursor, encode_cursor
from ahanroba_common.platform import CoreError, CoreUnavailable
from ahanroba_common.ratelimit import Limit, enforce

PREVIEW_LIMIT = Limit("campaign_preview", 30, 3600)
PREVIEW_SAMPLES = 10
GOAL_KIND = {
    CampaignGoal.OUTREACH: TemplateKind.OUTREACH,
    CampaignGoal.NURTURE: TemplateKind.NURTURE,
    CampaignGoal.RE_PERMISSION: TemplateKind.RE_PERMISSION,
}
EDITABLE = {CampaignStatus.DRAFT}


async def _steps(session: AsyncSession, campaign_id: str) -> list[CampaignStep]:
    return list(
        (
            await session.scalars(
                select(CampaignStep)
                .where(CampaignStep.campaign_id == campaign_id)
                .order_by(CampaignStep.order)
            )
        ).all()
    )


async def _campaigns_out(session: AsyncSession, campaigns: Sequence[Campaign]) -> list[CampaignOut]:
    """Fetch data for only the page, using the caller's tenant-scoped session."""
    if not campaigns:
        return []
    ids = [c.id for c in campaigns]
    totals = await session.execute(
        select(Enrollment.campaign_id, Enrollment.state, func.count())
        .where(Enrollment.campaign_id.in_(ids))
        .group_by(Enrollment.campaign_id, Enrollment.state)
    )
    counts: dict[str, dict[str, int]] = {}
    for campaign_id, state, count in totals:
        counts.setdefault(campaign_id, {})[str(state)] = int(count)
    ordered = await session.scalars(
        select(CampaignStep)
        .where(CampaignStep.campaign_id.in_(ids))
        .order_by(CampaignStep.campaign_id, CampaignStep.order)
    )
    steps: dict[str, list[StepOut]] = {}
    for step in ordered:
        steps.setdefault(step.campaign_id, []).append(StepOut.model_validate(step))
    return [_out(c, steps.get(c.id, []), counts.get(c.id, {})) for c in campaigns]


async def to_out(session: AsyncSession, c: Campaign) -> CampaignOut:
    return (await _campaigns_out(session, [c]))[0]


def _out(c: Campaign, steps: list[StepOut], counts: dict[str, int]) -> CampaignOut:
    return CampaignOut(
        id=c.id,
        name=c.name,
        goal=c.goal,
        role_title=c.role_title,
        status=c.status,
        pause_reason=c.pause_reason,
        audience=c.audience_ref,
        sender_id=c.sender_id,
        owner_id=c.owner_id,
        approval_ref=c.approval_ref,
        locale=c.locale,
        note_for_approver=c.note_for_approver,
        launch_summary=c.launch_summary,
        steps=steps,
        created_at=c.created_at,
        launched_at=c.launched_at,
        completed_at=c.completed_at,
        mission_id=c.mission_id,
        enrollment_counts=counts,
        version=c.version,
    )


async def load(ctx: Ctx, campaign_id: str, *, for_update: bool = False) -> Campaign:
    ctx.require(Action.CAMPAIGNS)
    stmt = select(Campaign).where(Campaign.id == campaign_id)
    if for_update:
        stmt = stmt.with_for_update(key_share=True)
    c = await ctx.session.scalar(stmt)
    if c is None:
        raise Problem(404, "not-found")
    return c


async def list_campaigns(
    ctx: Ctx,
    status: str | None,
    goal: str | None,
    limit: int,
    cursor: str | None,
    *,
    q: str | None = None,
    count_only: bool = False,
    include_total: bool = False,
) -> Page[CampaignOut]:
    ctx.require(Action.CAMPAIGNS)
    stmt = select(Campaign)
    if status:
        stmt = stmt.where(Campaign.status == status)
    if goal:
        stmt = stmt.where(Campaign.goal == goal)
    if q and q.strip():
        stmt = stmt.where(matches(q, Campaign.name, Campaign.role_title))
    total = None
    if count_only or include_total:
        total = await ctx.session.scalar(select(func.count()).select_from(stmt.subquery())) or 0
        if count_only:
            return Page(items=[], total=total)
    if cursor:
        stmt = stmt.where(Campaign.id < str(decode_cursor(cursor)[0]))
    rows = (await ctx.session.scalars(stmt.order_by(Campaign.id.desc()).limit(limit + 1))).all()
    return Page(
        items=await _campaigns_out(ctx.session, rows[:limit]),
        total=total,
        next_cursor=encode_cursor(rows[limit - 1].id) if len(rows) > limit else None,
    )


async def default_sender(ctx: Ctx) -> Sender:
    ctx.services.settings.require_sender()
    sender = await ctx.session.scalar(
        select(Sender).where(Sender.type == "resana_domain", Sender.org_level.is_(True))
    )
    if sender is None:
        sender = Sender(
            id=new_id("snd"),
            tenant_id=ctx.org_id,
            type="resana_domain",
            name=await org_text(ctx.session, ctx.org_id, "sender.resana_domain"),
            address=f"talent@{ctx.org_id.replace('_', '-')}.{ctx.services.settings.sending_domain}",
            org_level=True,
            daily_cap=50,
        )
        ctx.session.add(sender)
        await ctx.session.flush()
    return sender


async def create(ctx: Ctx, body: CampaignIn) -> CampaignOut:
    ctx.require(Action.CAMPAIGNS)
    sender_id = body.sender_id
    if not sender_id and ctx.services.settings.can_send:
        sender_id = (await default_sender(ctx)).id
    if sender_id and await ctx.session.get(Sender, sender_id) is None:
        raise Problem(409, "sender-not-connected")
    c = Campaign(
        id=new_id("cmp"),
        tenant_id=ctx.org_id,
        name=body.name,
        goal=str(body.goal),
        role_title=body.role_title,
        audience_ref=body.audience.model_dump(),
        sender_id=sender_id,
        status=str(CampaignStatus.DRAFT),
        owner_id=ctx.user_id,
        locale=body.locale or await org_locale(ctx.session, ctx.org_id),
        personalization_overrides={},
        mission_id=body.audience.mission_id if body.audience.kind == "mission" else None,
    )
    ctx.session.add(c)
    await ctx.session.flush()
    await _default_steps(ctx, c)
    await ctx.session.refresh(c)
    audit(ctx.session, ctx.org_id, ctx.user_id, "campaign.created", c.id)
    return await to_out(ctx.session, c)


async def _default_steps(ctx: Ctx, c: Campaign) -> None:
    from ahanroba_api.domain.templates import DEFAULT_TEMPLATES

    kind = GOAL_KIND[CampaignGoal(c.goal)]
    subject, body = (
        DEFAULT_TEMPLATES.get((kind, Channel.EMAIL, c.locale))
        or DEFAULT_TEMPLATES[(TemplateKind.OUTREACH, Channel.EMAIL, c.locale)]
    )
    ctx.session.add(
        CampaignStep(
            id=new_id("stp"),
            tenant_id=ctx.org_id,
            campaign_id=c.id,
            order=1,
            channel="email",
            delay_days=0,
            subject=subject,
            body=body,
        )
    )
    await ctx.session.flush()


async def update(ctx: Ctx, campaign_id: str, body: CampaignPatch, if_match: str) -> CampaignOut:
    c = await load(ctx, campaign_id, for_update=True)
    check_if_match(if_match, c.version)
    if c.status not in EDITABLE:
        raise Problem(409, "campaign-not-editable")
    data = body.model_dump(exclude_unset=True)
    if "audience" in data and data["audience"] is not None:
        c.audience_ref = data.pop("audience")
    for key, value in data.items():
        setattr(c, key, value)
    c.bump()
    await ctx.session.flush()
    return await to_out(ctx.session, c)


async def set_steps(ctx: Ctx, campaign_id: str, body: StepsIn) -> CampaignOut:
    c = await load(ctx, campaign_id, for_update=True)
    if c.status not in EDITABLE:
        raise Problem(409, "campaign-not-editable")
    settings, _ = await org_settings(ctx.session, ctx.org_id)
    steps = body.steps
    templates = {s.template_id for s in steps if s.template_id is not None}
    if templates:
        found = set(
            (
                await ctx.session.scalars(
                    select(MessageTemplate.id).where(MessageTemplate.id.in_(templates))
                )
            ).all()
        )
        if templates - found:
            raise Problem(404, "not-found", detail="template not found")
    if c.goal == CampaignGoal.RE_PERMISSION and len(steps) > 1:
        raise Problem(409, "single-step-only")
    for s in steps[1:]:
        if s.delay_days < settings.min_step_gap_days:
            raise Problem(409, "steps-too-close", min_gap_days=settings.min_step_gap_days)
    await ctx.session.execute(delete(CampaignStep).where(CampaignStep.campaign_id == campaign_id))
    for order, s in enumerate(steps, start=1):
        ctx.session.add(
            CampaignStep(
                id=new_id("stp"),
                tenant_id=ctx.org_id,
                campaign_id=campaign_id,
                order=order,
                channel=str(s.channel),
                delay_days=0 if order == 1 else s.delay_days,
                subject=s.subject,
                body=s.body,
                template_id=s.template_id,
                personalization=s.personalization,
            )
        )
    c.bump()
    await ctx.session.flush()
    return await to_out(ctx.session, c)


async def audience_ids(ctx: Ctx, c: Campaign) -> tuple[list[str], list[str]]:
    ref = c.audience_ref or {}
    kind = ref.get("kind")
    network_refs: list[str] = []
    if kind == "pool":
        refs = list(
            (
                await ctx.session.scalars(
                    select(PoolMembership.talent_ref).where(
                        PoolMembership.pool_id == ref.get("pool_id")
                    )
                )
            ).all()
        )
        network_refs = [r for r in refs if r.startswith("network:")]
        ids = [r for r in refs if r.startswith("tal_")]
    elif kind == "talent_ids":
        ids = list(ref.get("talent_ids") or [])
    elif kind == "mission":
        rows = (
            await ctx.session.scalars(
                select(ShortlistItem.talent_ref).where(
                    ShortlistItem.mission_id == ref.get("mission_id"),
                    ShortlistItem.decision.in_([Decision.APPROVED, Decision.EDITED]),
                )
            )
        ).all()
        ids = [r for r in rows if r and r.startswith("tal_")]
        network_refs = [r for r in rows if r and r.startswith("network:")]
    elif kind == "re_permission":
        from ahanroba_api.services.compliance import re_permission_candidates

        ids = await re_permission_candidates(ctx.session)
    else:
        ids = []
    live = list(
        (
            await ctx.session.scalars(
                select(TalentRecord.id).where(
                    TalentRecord.id.in_(ids), TalentRecord.merged_into.is_(None)
                )
            )
        ).all()
    )
    return sorted(set(live)), network_refs


async def _candidates(
    ctx: Ctx, c: Campaign, ids: Sequence[str]
) -> tuple[list[Candidate], dict[str, TalentRecord]]:
    verdict_map = await cty.recompute(ctx.session, ctx.org_id, ids)
    records = {
        r.id: r
        for r in (
            await ctx.session.scalars(select(TalentRecord).where(TalentRecord.id.in_(list(ids))))
        ).all()
    }
    off_names = await talent_svc.off_limits_names(ctx.session)
    org, _ = await org_settings(ctx.session, ctx.org_id)
    last_reply: dict[str, ReplyClass] = {}
    for tid, klass, override in (
        await ctx.session.execute(
            select(Reply.talent_id, Reply.class_, Reply.human_override)
            .where(Reply.talent_id.in_(list(ids)))
            .order_by(Reply.received_at)
        )
    ).all():
        last_reply[tid] = ReplyClass(override or klass)
    enrolled = set(
        (
            await ctx.session.scalars(
                select(Enrollment.talent_id).where(
                    Enrollment.campaign_id == c.id, Enrollment.state != EnrollmentState.QUEUED
                )
            )
        ).all()
    )
    out = [
        Candidate(
            talent_id=tid,
            verdicts=verdict_map.get(tid, {}),
            off_limits=bool(matches_off_limits(list(records[tid].companies or []), off_names)),
            kadr_active=org.kadr_enabled
            and in_kadr(records[tid].kadr_candidate_ref, records[tid].kadr_status),
            last_reply=last_reply.get(tid),
            already_enrolled=tid in enrolled,
        )
        for tid in ids
        if tid in records
    ]
    return out, records


def _channels(steps: Sequence[CampaignStep]) -> list[str]:
    return list(dict.fromkeys(s.channel for s in steps))


async def _render_context(ctx: Ctx, c: Campaign) -> msg.RenderContext:
    us, _ = await user_settings(ctx.session, ctx.org_id, c.owner_id)
    os_, _ = await org_settings(ctx.session, ctx.org_id)
    org = await msg.org_name(ctx.services, ctx.org_id, c.locale)
    signature = us.signature or os_.org_signature or org
    return msg.RenderContext(
        org=org,
        role_title=c.role_title or c.name,
        signature=signature,
        locale=c.locale,
        preview_url=f"{ctx.services.settings.public_url}/p/preview",
    )


async def preview(ctx: Ctx, campaign_id: str) -> PreviewOut:
    c = await load(ctx, campaign_id)
    await enforce(ctx.services.redis, PREVIEW_LIMIT, f"{ctx.org_id}:{ctx.user_id}")
    steps = await _steps(ctx.session, c.id)
    if not steps:
        raise Problem(422, "validation-error", detail="add at least one step")
    goal = CampaignGoal(c.goal)
    ids, network_refs = await audience_ids(ctx, c)
    candidates, records = await _candidates(ctx, c, ids)
    channels = _channels(steps)
    reasons = [exclusion_reason(cand, channels, goal) for cand in candidates]
    reasons.extend("network_only" for _ in network_refs)
    included = [cand for cand, r in zip(candidates, reasons, strict=False) if r is None]
    rc = await _render_context(ctx, c)
    sample_records = [records[cand.talent_id] for cand in included[:PREVIEW_SAMPLES]]
    lines = await msg.personal_lines(
        ctx.services, sample_records, ctx.org_id, c.locale, c.personalization_overrides or {}
    )
    provs = await msg.primary_provenance(ctx.session, [r.id for r in sample_records])
    samples: list[SampleMessage] = []
    for cand in included[:PREVIEW_SAMPLES]:
        r = records[cand.talent_id]
        line, source = lines.get(r.id, ("", "rule"))
        vars_ = msg.variables(r, line, msg.provenance_for(provs.get(r.id), rc.org, c.locale), rc)
        ch = channel_for(cand, channels, goal) or channels[0]
        step = next((s for s in steps if s.channel == ch), steps[0])
        subject, body = msg.render_step(step, vars_)
        samples.append(
            SampleMessage(
                talent_id=r.id,
                display_name=r.name_for(ctx.lang),
                channel=ch,
                subject=subject,
                body=body,
                personal_line=line,
                personal_line_source=source,
            )
        )
    excluded = [
        ExcludedPerson(
            talent_id=cand.talent_id,
            display_name=records[cand.talent_id].name_for(ctx.lang),
            reason=r,
        )
        for cand, r in zip(candidates, reasons, strict=False)
        if r is not None
    ][:200]
    report = await msg.lint_steps(ctx.services, steps, GOAL_KIND[goal], ctx.org_id)
    settings, _ = await org_settings(ctx.session, ctx.org_id)
    per_channel = Counter(channel_for(cand, channels, goal) for cand in included)
    summary = summarize(reasons)
    return PreviewOut(
        audience=AudienceSummary(**summary),
        samples=samples,
        excluded=excluded,
        lint=report.as_dict(),
        send_window=msg.window_from(settings).describe(),
        estimated_sms_cost=Money(
            amount=msg.sms_cost(
                steps,
                {k or "": v for k, v in per_channel.items()},
                await entitlement(ctx.services, ctx.org_id, msg.SMS_PRICE_KEY, 0),
            )
        ),
        personalization_available=not any(
            s.personal_line_source == "ai_unavailable" for s in samples
        ),
    )


async def set_personal_line(ctx: Ctx, campaign_id: str, body: PersonalLineIn) -> CampaignOut:
    c = await load(ctx, campaign_id, for_update=True)
    if c.status not in {CampaignStatus.DRAFT, CampaignStatus.PENDING_APPROVAL}:
        raise Problem(409, "campaign-not-editable")
    from ahanroba_api.domain.personalization import unsupported_claims

    record = await ctx.session.get(TalentRecord, body.talent_id)
    if record is None:
        raise Problem(404, "not-found")
    problems = [
        p
        for p in unsupported_claims(body.personal_line, msg.facts_for(record, c.locale))
        if p.startswith(("sensitive", "flattery"))
    ]
    if problems:
        raise Problem(
            422,
            "template-lint-failed",
            detail="The sentence contains flattery or a sensitive attribute",
            violations=problems,
        )
    c.personalization_overrides = {
        **(c.personalization_overrides or {}),
        body.talent_id: body.personal_line,
    }
    await ctx.session.execute(
        sql_update(Enrollment)
        .where(Enrollment.campaign_id == c.id, Enrollment.talent_id == body.talent_id)
        .values(personal_line=body.personal_line, personal_line_source="edited")
    )
    c.bump()
    return await to_out(ctx.session, c)


async def launch(ctx: Ctx, campaign_id: str, body: LaunchIn) -> LaunchOut:
    c = await load(ctx, campaign_id, for_update=True)
    ctx.services.settings.require_sender()
    await enforce(ctx.services.redis, PREVIEW_LIMIT, f"{ctx.org_id}:{ctx.user_id}")
    if c.status == CampaignStatus.PENDING_APPROVAL:
        raise Problem(409, "approval-pending", approval_id=c.approval_ref)
    if c.status != CampaignStatus.DRAFT:
        raise Problem(409, "invalid-state", status_now=c.status)
    await require_outreach_allowed(ctx.session, ctx.org_id)
    sender = await ctx.session.get(Sender, c.sender_id) if c.sender_id else None
    if sender is None:
        raise Problem(409, "sender-not-connected")
    if sender.health == SenderHealth.SUSPENDED:
        raise Problem(423, "sender-suspended", sender_id=sender.id)
    steps = await _steps(ctx.session, c.id)
    if not steps:
        raise Problem(422, "validation-error", detail="add at least one step")
    goal = CampaignGoal(c.goal)
    report = await msg.lint_steps(ctx.services, steps, GOAL_KIND[goal], ctx.org_id)
    if not report.passed:
        raise Problem(422, "template-lint-failed", lint=report.as_dict())
    ids, network_refs = await audience_ids(ctx, c)
    candidates, records = await _candidates(ctx, c, ids)
    channels = _channels(steps)
    reasons = [exclusion_reason(cand, channels, goal) for cand in candidates]
    reasons.extend("network_only" for _ in network_refs)
    included = [cand for cand, r in zip(candidates, reasons, strict=False) if r is None]
    if not included:
        raise Problem(
            409,
            "contact-not-allowed",
            detail="Nobody in this audience can be contacted",
            audience=summarize(reasons),
        )
    email_steps = sum(1 for s in steps if s.channel == Channel.EMAIL)
    await check_capacity(
        ctx.services, ctx.session, ctx.org_id, c.id, planned=email_steps * len(included)
    )
    rc = await _render_context(ctx, c)
    lines = await msg.personal_lines(
        ctx.services,
        [records[x.talent_id] for x in included[:PREVIEW_SAMPLES]],
        ctx.org_id,
        c.locale,
        c.personalization_overrides or {},
    )
    provs = await msg.primary_provenance(ctx.session, [x.talent_id for x in included])
    await ctx.session.execute(
        delete(Enrollment).where(
            Enrollment.campaign_id == c.id, Enrollment.state == EnrollmentState.QUEUED
        )
    )
    samples: list[dict[str, Any]] = []
    for cand in included:
        r = records[cand.talent_id]
        line, source = lines.get(r.id, (None, None))
        ch = channel_for(cand, channels, goal) or channels[0]
        vars_ = msg.variables(
            r, line or "", msg.provenance_for(provs.get(r.id), rc.org, c.locale), rc
        )
        step = next((s for s in steps if s.channel == ch), steps[0])
        subject, rendered = msg.render_step(step, vars_)
        ctx.session.add(
            Enrollment(
                id=new_id("enr"),
                tenant_id=ctx.org_id,
                campaign_id=c.id,
                talent_id=r.id,
                state=str(EnrollmentState.QUEUED),
                channel=ch,
                personal_line=line,
                personal_line_source=source,
                personalized_preview=rendered if line is not None else None,
            )
        )
        if len(samples) < PREVIEW_SAMPLES:
            samples.append({"talent_id": r.id, "channel": ch, "subject": subject, "body": rendered})
    settings, _ = await org_settings(ctx.session, ctx.org_id)
    summary = summarize(reasons)
    per_channel = Counter(channel_for(cand, channels, goal) for cand in included)
    cost = Money(
        amount=msg.sms_cost(
            steps,
            {k or "": v for k, v in per_channel.items()},
            await entitlement(ctx.services, ctx.org_id, msg.SMS_PRICE_KEY, 0),
        )
    )
    window = msg.window_from(settings).describe()
    c.note_for_approver = body.note_for_approver or c.note_for_approver
    c.launch_summary = {
        "audience": summary,
        "lint": report.as_dict(),
        "send_window": window,
        "estimated_sms_cost": cost.model_dump(),
        "daily_cap": sender.daily_cap,
        "requested_by": ctx.user_id,
        "requested_at": now().isoformat(),
    }
    autonomous = (
        goal == CampaignGoal.NURTURE
        and settings.nurture_autonomy == "autonomous_within_limits"
        and len(included) <= settings.nurture_daily_cap
        and all(x.last_reply == ReplyClass.INTERESTED for x in included)
    )
    approval_id: str | None = None
    if autonomous:
        from ahanroba_api.campaigns.lifecycle import start

        c.status = str(CampaignStatus.PENDING_APPROVAL)
        await ctx.session.flush()
        await start(ctx.services, ctx.session, ctx.org_id, c)
    else:
        approvers = campaign_approvers(
            requester_id=ctx.user_id,
            requester_role=ctx.role,
            audience_size=len(included),
            admins=await admin_ids(ctx.services, ctx.org_id),
            threshold=settings.large_campaign_threshold,
        )
        steps_card = [
            {
                "order": s.order,
                "channel": s.channel,
                "delay_days": s.delay_days,
                "subject": s.subject,
            }
            for s in steps
        ]
        try:
            approval = await ctx.services.platform.create_approval(
                {
                    "product": "ahanroba",
                    "kind": "campaign_launch",
                    "action_class": "outward",
                    "subject_ref": c.id,
                    "title": c.name,
                    "summary": await org_text(
                        ctx.session,
                        ctx.org_id,
                        "approval.audience",
                        included=summary["included"],
                        excluded=summary["excluded"],
                    ),
                    "approver_ids": approvers,
                    "requested_by": ctx.user_id,
                    "payload": {
                        "sender": {
                            "id": sender.id,
                            "name": sender.name,
                            "type": sender.type,
                            "daily_cap": sender.daily_cap,
                        },
                        "channels": channels,
                        "steps": steps_card,
                        "audience": summary,
                        "samples": samples,
                        "lint": report.as_dict(),
                        "send_window": window,
                        "estimated_sms_cost": cost.model_dump(),
                        "note_for_approver": c.note_for_approver,
                    },
                },
                org_id=ctx.org_id,
                key=f"launch:{c.id}:{c.version}",
            )
        except (CoreError, CoreUnavailable) as exc:
            raise Problem(503, "core-unavailable") from exc
        approval_id = str(approval["approval_id"])
        c.approval_ref = approval_id
        c.status = str(CampaignStatus.PENDING_APPROVAL)
        notify(
            ctx.session,
            ctx.org_id,
            [a for a in approvers if a != ctx.user_id],
            "campaign_pending_approval",
            params={
                "name": c.name,
                "included": summary["included"],
                "excluded": summary["excluded"],
            },
            link="/approvals",
        )
    c.bump()
    audit(
        ctx.session,
        ctx.org_id,
        ctx.user_id,
        "campaign.launch_requested",
        c.id,
        included=summary["included"],
        approval_id=approval_id,
    )
    return LaunchOut(
        campaign_id=c.id,
        status=c.status,
        approval_id=approval_id,
        audience=AudienceSummary(**summary),
        lint=report.as_dict(),
        send_window=window,
        estimated_sms_cost=cost,
    )


async def enrollments(
    ctx: Ctx, campaign_id: str, state: str | None, limit: int, cursor: str | None
) -> Page[EnrollmentOut]:
    await load(ctx, campaign_id)
    stmt = (
        select(Enrollment, TalentRecord.name_fa, TalentRecord.name_en)
        .join(TalentRecord, TalentRecord.id == Enrollment.talent_id)
        .where(Enrollment.campaign_id == campaign_id)
    )
    if state:
        stmt = stmt.where(Enrollment.state == state)
    if cursor:
        stmt = stmt.where(Enrollment.id > str(decode_cursor(cursor)[0]))
    rows = (await ctx.session.execute(stmt.order_by(Enrollment.id).limit(limit + 1))).all()
    items = [
        EnrollmentOut(
            id=e.id,
            talent_id=e.talent_id,
            display_name=preferred_name(fa, en, ctx.lang),
            state=e.state,
            channel=e.channel,
            last_step=e.last_step,
            stopped_reason=e.stopped_reason,
            personal_line=e.personal_line if not e.stopped_reason else None,
            enrolled_at=e.enrolled_at,
        )
        for e, fa, en in rows[:limit]
    ]
    return Page(
        items=items, next_cursor=encode_cursor(rows[limit - 1][0].id) if len(rows) > limit else None
    )


async def remove_enrollment(ctx: Ctx, campaign_id: str, talent_id: str) -> None:
    c = await load(ctx, campaign_id)
    e = await ctx.session.scalar(
        select(Enrollment)
        .where(Enrollment.campaign_id == campaign_id, Enrollment.talent_id == talent_id)
        .with_for_update(key_share=True)
    )
    if e is None:
        raise Problem(404, "not-found")
    if e.state == EnrollmentState.QUEUED:
        await ctx.session.delete(e)
        return
    if e.state == EnrollmentState.ACTIVE:
        if c.core_sequence_id and e.core_enrollment_id:
            try:
                await ctx.services.platform.stop_enrollment(
                    c.core_sequence_id, e.core_enrollment_id, "removed", org_id=ctx.org_id
                )
            except (CoreError, CoreUnavailable) as exc:
                raise Problem(503, "core-unavailable") from exc
        e.state = str(EnrollmentState.STOPPED)
        e.stopped_reason = "removed_by_recruiter"
    audit(
        ctx.session,
        ctx.org_id,
        ctx.user_id,
        "campaign.enrollment_removed",
        campaign_id,
        talent_id=talent_id,
    )


async def stats(ctx: Ctx, campaign_id: str) -> CampaignStats:
    await load(ctx, campaign_id)
    msgs = (
        await ctx.session.execute(
            select(
                OutboundMessage.step, OutboundMessage.channel, OutboundMessage.status, func.count()
            )
            .where(OutboundMessage.campaign_id == campaign_id)
            .group_by(OutboundMessage.step, OutboundMessage.channel, OutboundMessage.status)
        )
    ).all()
    replies = (
        await ctx.session.execute(
            select(func.coalesce(Reply.human_override, Reply.class_), Reply.channel, func.count())
            .where(Reply.campaign_id == campaign_id)
            .group_by(func.coalesce(Reply.human_override, Reply.class_), Reply.channel)
        )
    ).all()
    by_step: dict[int, dict[str, int]] = {}
    by_channel: dict[str, dict[str, int]] = {}
    totals = Counter[str]()
    for step, channel, status, n in msgs:
        bucket = by_step.setdefault(int(step or 0), Counter())
        key = (
            "delivered"
            if status == "delivered"
            else "bounced"
            if status in {"bounced", "failed"}
            else "complained"
            if status == "complained"
            else "sent"
        )
        bucket[key] += n
        by_channel.setdefault(channel, Counter())[key] += n
        totals[key] += n
    totals["sent"] += totals["delivered"] + totals["bounced"] + totals["complained"]
    classes = Counter[str]()
    for klass, channel, n in replies:
        classes[klass] += n
        by_channel.setdefault(channel, Counter())["replied"] += n
    totals["replied"] = sum(classes.values())
    totals["positive"] = classes.get("interested", 0)
    totals["unsubscribed"] = classes.get("unsubscribe", 0)
    return CampaignStats(
        totals=dict(totals),
        by_step=[{"step": k, **dict(v)} for k, v in sorted(by_step.items())],
        by_channel={k: dict(v) for k, v in by_channel.items()},
        reply_classes=dict(classes),
    )


NAME_LIMIT = 200


def copy_name(name: str, suffix: str) -> str:
    return name[: NAME_LIMIT - len(suffix)].rstrip() + suffix


async def clone(ctx: Ctx, campaign_id: str) -> CampaignOut:
    src = await load(ctx, campaign_id)
    c = Campaign(
        id=new_id("cmp"),
        tenant_id=ctx.org_id,
        name=copy_name(src.name, await org_text(ctx.session, ctx.org_id, "campaign.copy_suffix")),
        goal=src.goal,
        role_title=src.role_title,
        audience_ref=src.audience_ref,
        sender_id=src.sender_id,
        status=str(CampaignStatus.DRAFT),
        owner_id=ctx.user_id,
        locale=src.locale,
        personalization_overrides={},
        mission_id=src.mission_id,
    )
    ctx.session.add(c)
    for s in await _steps(ctx.session, src.id):
        ctx.session.add(
            CampaignStep(
                id=new_id("stp"),
                tenant_id=ctx.org_id,
                campaign_id=c.id,
                order=s.order,
                channel=s.channel,
                delay_days=s.delay_days,
                subject=s.subject,
                body=s.body,
                template_id=s.template_id,
                personalization=s.personalization,
            )
        )
    await ctx.session.flush()
    await ctx.session.refresh(c)
    return await to_out(ctx.session, c)


async def add_to_draft(ctx: Ctx, campaign_id: str, talent_ids: Sequence[str]) -> None:
    c = await load(ctx, campaign_id, for_update=True)
    if c.status != CampaignStatus.DRAFT:
        raise Problem(409, "campaign-not-editable")
    if not talent_ids:
        return
    ref = dict(c.audience_ref or {})
    if ref.get("kind") != "talent_ids":
        ids, _ = await audience_ids(ctx, c)
        ref = {"kind": "talent_ids", "talent_ids": ids}
    current = set(ref.get("talent_ids") or [])
    combined = current.union(talent_ids)
    if combined == current:
        return
    if len(combined) > 5000:
        raise Problem(
            422,
            "validation-error",
            detail="A draft accepts up to 5000 people. Select fewer people and try again.",
        )
    ref["talent_ids"] = sorted(combined)
    c.audience_ref = ref
    c.bump()


async def from_mission(ctx: Ctx, mission: SourcingMission) -> CampaignOut:
    approved = await ctx.session.scalar(
        select(func.count())
        .select_from(ShortlistItem)
        .where(
            ShortlistItem.mission_id == mission.id,
            ShortlistItem.decision.in_([Decision.APPROVED, Decision.EDITED]),
        )
    )
    if not approved:
        raise Problem(409, "invalid-state", detail="approve at least one shortlist item first")
    created = await create(
        ctx,
        CampaignIn.model_validate(
            {
                "name": await org_text(
                    ctx.session, ctx.org_id, "campaign.from_mission", title=mission.title
                ),
                "goal": "outreach",
                "role_title": mission.title,
                "audience": {"kind": "mission", "mission_id": mission.id},
            }
        ),
    )
    c = await ctx.session.get(Campaign, created.id)
    if c is not None:
        overrides: dict[str, str] = {}
        for item in (
            await ctx.session.scalars(
                select(ShortlistItem).where(
                    ShortlistItem.mission_id == mission.id,
                    ShortlistItem.decision == Decision.EDITED,
                )
            )
        ).all():
            if item.talent_ref and item.edited_message:
                overrides[item.talent_ref] = item.edited_message
        c.personalization_overrides = overrides
        c.mission_id = mission.id
    return await to_out(ctx.session, c) if c else created


def utc(dt: datetime | None) -> datetime | None:
    return dt.astimezone(UTC) if dt else None
