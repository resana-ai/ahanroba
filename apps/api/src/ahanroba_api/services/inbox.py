from sqlalchemy import and_, func, or_, select

from ahanroba_api.campaigns import replies as replies_mod
from ahanroba_api.campaigns.messages import org_name
from ahanroba_api.context import Ctx
from ahanroba_api.domain import texts
from ahanroba_api.domain.contactability import allows_one_to_one
from ahanroba_api.domain.enums import (
    CHANNEL_CONTACT,
    Channel,
    ContactState,
    PreferenceSource,
    ReplyClass,
    TimelineKind,
)
from ahanroba_api.domain.records import preferred_name
from ahanroba_api.domain.replies import Classification
from ahanroba_api.domain.roles import Action
from ahanroba_api.models import (
    Campaign,
    ContactPoint,
    Enrollment,
    OutboundMessage,
    Reply,
    TalentRecord,
)
from ahanroba_api.schemas.work import (
    ClassifyIn,
    DirectMessageIn,
    DirectMessageOut,
    ReplyOut,
    ReplyThread,
)
from ahanroba_api.services import contactability as cty
from ahanroba_api.services import stages as stages_svc
from ahanroba_api.services import talent as talent_svc
from ahanroba_api.services.core import add_timeline, audit, org_locale, require_outreach_allowed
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
        **_out(r, preferred_name(fa, en, ctx.lang), cname).model_dump(), outbound=outbound
    )


async def reclassify(ctx: Ctx, reply_id: str, body: ClassifyIn) -> ReplyOut:
    ctx.require(Action.CAMPAIGNS)
    r = await ctx.session.get(Reply, reply_id, with_for_update={"key_share": True})
    if r is None:
        raise Problem(404, "not-found")
    previous = ReplyClass(r.human_override or r.class_)
    new = ReplyClass(body.reply_class)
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
            from ahanroba_api.services.core import now

            until = effects_for(c, now()).snooze_until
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
