from datetime import UTC, datetime, time, timedelta

from sqlalchemy import and_, func, or_, select

from ahanroba_api.campaigns import replies as replies_mod
from ahanroba_api.campaigns.messages import org_name
from ahanroba_api.context import Ctx
from ahanroba_api.domain import texts
from ahanroba_api.domain.contactability import allows_one_to_one
from ahanroba_api.domain.enums import (
    CHANNEL_CONTACT,
    CampaignGoal,
    CampaignStatus,
    Channel,
    ContactState,
    EnrollmentState,
    PreferenceSource,
    ReplyClass,
    TimelineKind,
)
from ahanroba_api.domain.records import preferred_name
from ahanroba_api.domain.replies import Classification, has_unsubscribe_words
from ahanroba_api.domain.roles import Action
from ahanroba_api.models import (
    Campaign,
    ContactPoint,
    Enrollment,
    OutboundMessage,
    Reply,
    Sender,
    TalentRecord,
)
from ahanroba_api.schemas.work import (
    ClassifyIn,
    ConfirmReturn,
    DirectMessageIn,
    DirectMessageOut,
    ReplyOut,
    ReplyThread,
    ReturnWindow,
)
from ahanroba_api.services import contactability as cty
from ahanroba_api.services import core
from ahanroba_api.services import stages as stages_svc
from ahanroba_api.services import talent as talent_svc
from ahanroba_api.services.core import (
    add_timeline,
    audit,
    org_locale,
    org_settings,
    require_outreach_allowed,
)
from ahanroba_common.errors import Problem
from ahanroba_common.ids import new_id
from ahanroba_common.pagination import Page, decode_time_cursor, encode_cursor
from ahanroba_common.platform import CoreError, CoreUnavailable
from ahanroba_common.ratelimit import Limit, enforce

DIRECT_LIMIT = Limit("direct_messages", 100, 86400)


def _out(r: Reply, name: str | None, campaign: str | None) -> ReplyOut:
    return ReplyOut(
        id=r.id,
        talent_id=r.talent_id,
        display_name=name,
        campaign_id=r.campaign_id,
        campaign_name=campaign,
        channel=r.channel,
        reply_class=r.human_override or r.class_,
        confidence=r.confidence,
        needs_review=r.needs_review and r.human_override is None,
        human_override=r.human_override,
        snooze_until=r.snooze_until,
        body=r.body,
        received_at=r.received_at,
        assignee_id=r.assignee_id,
        handled=r.handled,
    )


async def list_replies(
    ctx: Ctx,
    *,
    klass: str | None,
    campaign_id: str | None,
    assignee: str | None,
    limit: int,
    cursor: str | None,
    handled: bool | None = None,
    count_only: bool = False,
    include_total: bool = False,
) -> Page[ReplyOut]:
    ctx.require(Action.CAMPAIGNS)
    stmt = (
        select(Reply, TalentRecord.name_fa, TalentRecord.name_en, Campaign.name)
        .join(TalentRecord, TalentRecord.id == Reply.talent_id)
        .outerjoin(Campaign, Campaign.id == Reply.campaign_id)
    )
    if klass == "needs_review":
        stmt = stmt.where(Reply.needs_review.is_(True), Reply.human_override.is_(None))
    elif klass:
        stmt = stmt.where(func.coalesce(Reply.human_override, Reply.class_) == klass)
    if campaign_id:
        stmt = stmt.where(Reply.campaign_id == campaign_id)
    if assignee == "me":
        stmt = stmt.where(Reply.assignee_id == ctx.user_id)
    elif assignee:
        stmt = stmt.where(Reply.assignee_id == assignee)
    if handled is not None:
        stmt = stmt.where(Reply.handled.is_(handled))
    total = None
    if count_only or include_total:
        total = await ctx.session.scalar(select(func.count()).select_from(stmt.subquery())) or 0
        if count_only:
            return Page(items=[], total=total)
    if cursor:
        ts, rid = decode_time_cursor(cursor)
        stmt = stmt.where(
            or_(Reply.received_at < ts, and_(Reply.received_at == ts, Reply.id < rid))
        )
    rows = (
        await ctx.session.execute(
            stmt.order_by(Reply.received_at.desc(), Reply.id.desc()).limit(limit + 1)
        )
    ).all()
    items = [_out(r, preferred_name(fa, en, ctx.lang), cname) for r, fa, en, cname in rows[:limit]]
    nxt = (
        encode_cursor(rows[limit - 1][0].received_at, rows[limit - 1][0].id)
        if len(rows) > limit
        else None
    )
    return Page(items=items, next_cursor=nxt, total=total)


def _return_window(r: Reply) -> ReturnWindow | None:
    if (
        r.class_ != ReplyClass.AUTO_REPLY
        or not r.needs_review
        or r.handled
        or r.human_override is not None
        or r.confirmed_return_date is not None
        or not r.campaign_id
        or not r.enrollment_id
        or has_unsubscribe_words(r.body or "")
    ):
        return None
    today = core.now().date()
    return ReturnWindow(
        first=today + timedelta(days=1),
        last=today + timedelta(days=replies_mod.MAX_OOO_DAYS),
    )


async def thread(ctx: Ctx, reply_id: str) -> ReplyThread:
    ctx.require(Action.CAMPAIGNS)
    row = (
        await ctx.session.execute(
            select(Reply, TalentRecord.name_fa, TalentRecord.name_en, Campaign.name)
            .join(TalentRecord, TalentRecord.id == Reply.talent_id)
            .outerjoin(Campaign, Campaign.id == Reply.campaign_id)
            .where(Reply.id == reply_id)
        )
    ).first()
    if row is None:
        raise Problem(404, "not-found")
    r, fa, en, cname = row
    outbound = []
    if r.enrollment_id:
        e = await ctx.session.get(Enrollment, r.enrollment_id)
        msgs = (
            await ctx.session.scalars(
                select(OutboundMessage)
                .where(OutboundMessage.enrollment_id == r.enrollment_id)
                .order_by(OutboundMessage.at)
            )
        ).all()
        outbound = [
            {
                "step": m.step,
                "channel": m.channel,
                "status": m.status,
                "at": m.at.isoformat(),
                "preview": e.personalized_preview if e and m.step == 1 else None,
            }
            for m in msgs
        ]
    else:
        direct = (
            await ctx.session.scalars(
                select(OutboundMessage)
                .where(
                    OutboundMessage.talent_id == r.talent_id,
                    OutboundMessage.kind == "direct",
                    OutboundMessage.at <= r.received_at,
                )
                .order_by(OutboundMessage.at.desc())
                .limit(5)
            )
        ).all()
        outbound = [
            {"step": None, "channel": m.channel, "status": m.status, "at": m.at.isoformat()}
            for m in reversed(direct)
        ]
    audit(ctx.session, ctx.org_id, ctx.user_id, "reply.viewed", reply_id)
    return ReplyThread(
        **_out(r, preferred_name(fa, en, ctx.lang), cname).model_dump(),
        outbound=outbound,
        confirmed_return_date=r.confirmed_return_date,
        return_window=_return_window(r),
    )


async def _check_contact(ctx: Ctx, campaign: Campaign, enrollment: Enrollment) -> None:
    tid = enrollment.talent_id
    states = await cty.recompute(ctx.session, ctx.org_id, [tid])
    verdict = states.get(tid, {}).get(enrollment.channel)
    if verdict is None:
        raise Problem(409, "contact-not-allowed")
    if verdict.state == ContactState.ALLOWED or (
        campaign.goal == CampaignGoal.RE_PERMISSION
        and verdict.state == ContactState.RE_PERMISSION_ONLY
    ):
        return
    # A recent enrollment counts against *another* campaign, not against its own next step.
    if verdict.reason == "contacted_last_30_days":
        settings, _ = await org_settings(ctx.session, ctx.org_id)
        other = await ctx.session.scalar(
            select(Enrollment.id).where(
                Enrollment.talent_id == tid,
                Enrollment.id != enrollment.id,
                Enrollment.state != EnrollmentState.QUEUED,
                Enrollment.enrolled_at > core.now() - timedelta(days=settings.frequency_cap_days),
            )
        )
        if other is None:
            return
    raise Problem(409, "contact-not-allowed")


async def confirm_return(ctx: Ctx, reply_id: str, body: ConfirmReturn) -> ConfirmReturn:
    ctx.require(Action.CAMPAIGNS)
    ctx.require_person()
    r = await ctx.session.get(Reply, reply_id, with_for_update=True)
    if r is None:
        raise Problem(404, "not-found")
    window = _return_window(r)
    if not window or not r.campaign_id or not r.enrollment_id:
        raise Problem(409, "invalid-state")
    if not window.first <= body.return_date <= window.last:
        raise Problem(422, "validation-error", field="return_date")
    ctx.services.settings.require_sender()
    await require_outreach_allowed(ctx.session, ctx.org_id)
    campaign = await ctx.session.get(Campaign, r.campaign_id, with_for_update=True)
    if not campaign or campaign.status != CampaignStatus.RUNNING or not campaign.core_sequence_id:
        raise Problem(409, "invalid-state")
    if campaign.sender_id:
        sender = await ctx.session.get(Sender, campaign.sender_id)
        if sender is None or sender.health == "suspended":
            raise Problem(423, "sender-suspended")
    e = await ctx.session.get(Enrollment, r.enrollment_id, with_for_update=True)
    if (
        not e
        or e.state != EnrollmentState.ACTIVE
        or e.stopped_reason
        or not e.core_enrollment_id
        or e.campaign_id != campaign.id
        or e.talent_id != r.talent_id
    ):
        raise Problem(409, "invalid-state")
    newer = await ctx.session.scalar(
        select(Reply.id).where(
            Reply.enrollment_id == e.id, Reply.id != r.id, Reply.received_at >= r.received_at
        )
    )
    if newer:
        raise Problem(409, "invalid-state")
    await _check_contact(ctx, campaign, e)
    due = datetime.combine(body.return_date, time(9), UTC)
    if e.next_step_at and e.next_step_at > due:
        due = e.next_step_at
    try:
        await ctx.services.platform.resume_enrollment(
            campaign.core_sequence_id, e.core_enrollment_id, due.isoformat(), org_id=ctx.org_id
        )
    except (CoreError, CoreUnavailable) as exc:
        raise Problem(503, "core-unavailable") from exc
    e.next_step_at = due
    r.confirmed_return_date = body.return_date
    r.needs_review = False
    r.handled = True
    r.human_override = str(ReplyClass.AUTO_REPLY)
    audit(
        ctx.session,
        ctx.org_id,
        ctx.user_id,
        "reply.return_confirmed",
        reply_id,
        return_date=body.return_date.isoformat(),
    )
    return body


async def reclassify(ctx: Ctx, reply_id: str, body: ClassifyIn) -> ReplyOut:
    ctx.require(Action.CAMPAIGNS)
    r = await ctx.session.get(Reply, reply_id, with_for_update={"key_share": True})
    if r is None:
        raise Problem(404, "not-found")
    previous = ReplyClass(r.human_override or r.class_)
    new = ReplyClass(body.reply_class)
    if new == ReplyClass.AUTO_REPLY and _return_window(r) is not None:
        raise Problem(409, "invalid-state")
    r.human_override = str(new)
    r.handled = True
    audit(
        ctx.session,
        ctx.org_id,
        ctx.user_id,
        "reply.reclassified",
        reply_id,
        previous=str(previous),
        new=str(new),
    )
    if new != previous:
        c = Classification(new, 1.0, body.snooze_until, source="human")
        if new == ReplyClass.UNSUBSCRIBE:
            await replies_mod.opt_out(
                ctx.services,
                ctx.session,
                ctx.org_id,
                r.talent_id,
                None,
                PreferenceSource.RECRUITER,
            )
        elif new in {ReplyClass.NOT_NOW, ReplyClass.NOT_INTERESTED}:
            from ahanroba_api.domain.replies import effects_for

            until = effects_for(c, core.now()).snooze_until
            if until:
                await replies_mod.snooze(
                    ctx.session,
                    ctx.org_id,
                    r.talent_id,
                    until,
                    PreferenceSource.RECRUITER,
                )
        await stages_svc.on_reply(ctx.session, ctx.org_id, r.talent_id, new)
        await ctx.session.flush()
        await cty.recompute(ctx.session, ctx.org_id, [r.talent_id])
    record = await ctx.session.get(TalentRecord, r.talent_id)
    campaign = await ctx.session.get(Campaign, r.campaign_id) if r.campaign_id else None
    return _out(
        r, record.name_for(ctx.lang) if record else None, campaign.name if campaign else None
    )


async def assign(ctx: Ctx, reply_id: str, assignee_id: str) -> ReplyOut:
    ctx.require(Action.CAMPAIGNS)
    r = await ctx.session.get(Reply, reply_id)
    if r is None:
        raise Problem(404, "not-found")
    r.assignee_id = assignee_id
    record = await ctx.session.get(TalentRecord, r.talent_id)
    return _out(r, record.name_for(ctx.lang) if record else None, None)


async def direct_message(ctx: Ctx, talent_id: str, body: DirectMessageIn) -> DirectMessageOut:
    ctx.require(Action.CAMPAIGNS)
    await talent_svc.load(ctx, talent_id)
    ctx.services.settings.require_sender()
    await require_outreach_allowed(ctx.session, ctx.org_id)
    await enforce(ctx.services.redis, DIRECT_LIMIT, f"{ctx.org_id}:{ctx.user_id}")
    verdict = (
        (await cty.recompute(ctx.session, ctx.org_id, [talent_id]))
        .get(talent_id, {})
        .get(str(body.channel))
    )
    if verdict is None or not allows_one_to_one(verdict.state):
        raise Problem(
            409,
            "contact-not-allowed",
            contactability={
                "channel": str(body.channel),
                "state": str(verdict.state if verdict else ContactState.BLOCKED),
                "reason": verdict.reason if verdict else "no_contact_point",
            },
        )
    cp = await ctx.session.scalar(
        select(ContactPoint).where(
            ContactPoint.talent_id == talent_id,
            ContactPoint.type == CHANNEL_CONTACT[Channel(body.channel)],
            ContactPoint.bounced.is_(False),
        )
    )
    if cp is None:
        raise Problem(
            409,
            "contact-not-allowed",
            contactability={
                "channel": str(body.channel),
                "state": "blocked",
                "reason": "no_contact_point",
            },
        )
    from ahanroba_api.campaigns.lifecycle import issue_token, link_set
    from ahanroba_api.campaigns.messages import primary_provenance, provenance_for

    token = await issue_token(
        ctx.session,
        ctx.org_id,
        talent_id,
        campaign_id=None,
        enrollment_id=None,
        channel=str(body.channel),
    )
    locale = body.locale or await org_locale(ctx.session, ctx.org_id)
    links = link_set(ctx.services.settings.public_url, token, locale)
    org = await org_name(ctx.services, ctx.org_id, locale)
    prov = provenance_for(
        (await primary_provenance(ctx.session, [talent_id])).get(talent_id), org, locale
    )
    footer = f"\n\n{prov}\n" + texts.text(
        "message.footer",
        locale,
        preference_url=links["preference_url"],
        unsubscribe_url=links["unsubscribe_url"],
    )
    value = ctx.services.cipher.decrypt(ctx.org_id, cp.value_encrypted)
    key = new_id("msg")
    try:
        sent = await ctx.services.platform.send_message(
            {
                "channel": str(body.channel),
                "to": {"email" if body.channel == Channel.EMAIL else "phone": value},
                "contact_hashes": {str(body.channel): cp.value_hash},
                "subject": body.subject,
                "body": body.body + footer,
                "headers": {
                    "List-Unsubscribe": f"<{links['list_unsubscribe_url']}>",
                    "List-Unsubscribe-Post": "List-Unsubscribe=One-Click",
                }
                if body.channel == Channel.EMAIL
                else {},
                "kind": "direct",
                "ref": talent_id,
            },
            org_id=ctx.org_id,
            key=key,
        )
    except (CoreError, CoreUnavailable) as exc:
        raise Problem(503, "core-unavailable") from exc
    ctx.session.add(
        OutboundMessage(
            id=str(sent["message_id"]),
            tenant_id=ctx.org_id,
            talent_id=talent_id,
            channel=str(body.channel),
            kind="direct",
            status=str(sent.get("status", "sent")),
            sent_by=ctx.user_id,
        )
    )
    await add_timeline(
        ctx.session,
        ctx.org_id,
        talent_id,
        TimelineKind.MESSAGE_SENT,
        summary=(body.subject or body.body)[:120],
        actor_id=ctx.user_id,
        meta={"channel": str(body.channel), "direct": True},
    )
    audit(
        ctx.session,
        ctx.org_id,
        ctx.user_id,
        "message.direct_sent",
        talent_id,
        channel=str(body.channel),
    )
    return DirectMessageOut(
        message_id=str(sent["message_id"]),
        status=str(sent.get("status", "sent")),
        channel=str(body.channel),
    )
