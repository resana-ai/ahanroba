from datetime import timedelta

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from ahanroba_api.campaigns.lifecycle import pause
from ahanroba_api.campaigns.messages import ai_json
from ahanroba_api.container import Services
from ahanroba_api.context import Ctx
from ahanroba_api.domain.enums import (
    CampaignStatus,
    Channel,
    PauseReason,
    ReplyClass,
    SenderHealth,
    TemplateKind,
)
from ahanroba_api.domain.roles import Action
from ahanroba_api.domain.templates import REQUIRED_BLOCKS, lint, variables_in
from ahanroba_api.http import check_if_match
from ahanroba_api.models import Campaign, MessageTemplate, OutboundMessage, Reply, Sender
from ahanroba_api.schemas.work import (
    MailboxConnection,
    SenderHealthOut,
    SenderIn,
    SenderOut,
    SenderPatch,
    TemplateIn,
    TemplateOut,
    TemplatePatch,
)
from ahanroba_api.services.core import admin_ids, audit, notify, now, org_locale, org_text
from ahanroba_common.errors import Problem
from ahanroba_common.ids import new_id
from ahanroba_common.platform import CoreError, CoreUnavailable

UNSUB_THRESHOLD = 0.02
COMPLAINT_THRESHOLD = 0.001
MIN_VOLUME = 50
WINDOW = timedelta(days=7)


async def list_senders(ctx: Ctx) -> list[SenderOut]:
    ctx.require(Action.CAMPAIGNS)
    rows = await ctx.session.scalars(
        select(Sender)
        .where(or_(Sender.org_level.is_(True), Sender.owner_id == ctx.user_id))
        .order_by(Sender.created_at)
    )
    return [SenderOut.model_validate(s) for s in rows.all()]


async def create_sender(ctx: Ctx, body: SenderIn) -> SenderOut:
    ctx.require(Action.CAMPAIGNS)
    ctx.services.settings.require_sender()
    if body.type in {"resana_domain", "sms"}:
        ctx.require(Action.ORG_SENDERS)
        existing = await ctx.session.scalar(
            select(Sender).where(Sender.type == body.type, Sender.org_level.is_(True))
        )
        if existing:
            return SenderOut.model_validate(existing)
        sender = Sender(
            id=new_id("snd"),
            tenant_id=ctx.org_id,
            type=body.type,
            name=body.name
            or await org_text(
                ctx.session,
                ctx.org_id,
                "sender.sms" if body.type == "sms" else "sender.resana_domain",
            ),
            address=None
            if body.type == "sms"
            else f"talent@{ctx.org_id.replace('_', '-')}.{ctx.services.settings.sending_domain}",
            org_level=True,
            daily_cap=500 if body.type == "sms" else 50,
        )
    else:
        try:
            connections = await ctx.services.platform.connections(ctx.org_id)
        except (CoreError, CoreUnavailable) as exc:
            raise Problem(503, "core-unavailable") from exc
        conn = next(
            (
                c
                for c in connections
                if c.get("id") == body.connection_id
                and c.get("owner_id") == ctx.user_id
                and c.get("status") == "connected"
            ),
            None,
        )
        if conn is None:
            raise Problem(
                409, "sender-not-connected", detail="Connect your mailbox in Resana first"
            )
        sender = Sender(
            id=new_id("snd"),
            tenant_id=ctx.org_id,
            type="mailbox",
            name=body.name or conn["address"],
            address=conn["address"],
            connection_id=str(conn["id"]),
            owner_id=ctx.user_id,
            org_level=False,
            daily_cap=20,
            warmup_stage=0,
        )
    ctx.session.add(sender)
    await ctx.session.flush()
    await ctx.session.refresh(sender)
    audit(ctx.session, ctx.org_id, ctx.user_id, "sender.created", sender.id)
    return SenderOut.model_validate(sender)


async def my_connections(ctx: Ctx) -> list[MailboxConnection]:
    ctx.require(Action.CAMPAIGNS)
    try:
        rows = await ctx.services.platform.connections(ctx.org_id)
    except (CoreError, CoreUnavailable) as exc:
        raise Problem(503, "core-unavailable") from exc
    used = set(
        (
            await ctx.session.scalars(
                select(Sender.connection_id).where(Sender.connection_id.is_not(None))
            )
        ).all()
    )
    return [
        MailboxConnection(
            connection_id=str(c["id"]),
            address=str(c.get("address") or ""),
            display_name=c.get("display_name"),
            provider=str(c.get("provider") or ""),
            status=str(c.get("status") or ""),
            in_use=str(c["id"]) in used,
        )
        for c in rows
        if c.get("owner_id") == ctx.user_id
    ]


async def patch_sender(ctx: Ctx, sender_id: str, body: SenderPatch, if_match: str) -> SenderOut:
    ctx.require(Action.ORG_SENDERS)
    sender = await ctx.session.get(Sender, sender_id, with_for_update={"key_share": True})
    if sender is None:
        raise Problem(404, "not-found")
    check_if_match(if_match, sender.version)
    for key, value in body.model_dump(exclude_unset=True).items():
        setattr(sender, key, value)
    sender.bump()
    audit(ctx.session, ctx.org_id, ctx.user_id, "sender.updated", sender_id)
    return SenderOut.model_validate(sender)


async def sender_health(ctx: Ctx, sender_id: str) -> SenderHealthOut:
    ctx.require(Action.CAMPAIGNS)
    sender = await ctx.session.get(Sender, sender_id)
    if sender is None:
        raise Problem(404, "not-found")
    await evaluate(ctx.services, ctx.session, ctx.org_id, sender, act=False)
    return SenderHealthOut(
        sender_id=sender.id,
        health=sender.health,
        unsub_rate_7d=sender.unsub_rate_7d,
        complaint_rate_7d=sender.complaint_rate_7d,
        bounce_rate_7d=sender.bounce_rate_7d,
        sent_7d=sender.sent_7d,
        thresholds={"unsubscribe": UNSUB_THRESHOLD, "complaint": COMPLAINT_THRESHOLD},
    )


async def evaluate(
    services: Services, session: AsyncSession, tenant_id: str, sender: Sender, *, act: bool = True
) -> SenderHealth:
    since = now() - WINDOW
    campaign_ids = list(
        (await session.scalars(select(Campaign.id).where(Campaign.sender_id == sender.id))).all()
    )
    sent = (
        await session.scalar(
            select(func.count())
            .select_from(OutboundMessage)
            .where(OutboundMessage.sender_id == sender.id, OutboundMessage.at >= since)
        )
        or 0
    )
    bounced = (
        await session.scalar(
            select(func.count())
            .select_from(OutboundMessage)
            .where(
                OutboundMessage.sender_id == sender.id,
                OutboundMessage.at >= since,
                OutboundMessage.status == "bounced",
            )
        )
        or 0
    )
    unsubs = (
        await session.scalar(
            select(func.count())
            .select_from(Reply)
            .where(
                Reply.campaign_id.in_(campaign_ids),
                Reply.received_at >= since,
                func.coalesce(Reply.human_override, Reply.class_) == ReplyClass.UNSUBSCRIBE,
            )
        )
        if campaign_ids
        else 0
    ) or 0
    complaints = (
        await session.scalar(
            select(func.count())
            .select_from(OutboundMessage)
            .where(
                OutboundMessage.sender_id == sender.id,
                OutboundMessage.at >= since,
                OutboundMessage.status == "complained",
            )
        )
        or 0
    )
    sender.sent_7d = int(sent)
    sender.unsub_rate_7d = round(unsubs / sent, 4) if sent else 0.0
    sender.complaint_rate_7d = round(complaints / sent, 4) if sent else 0.0
    sender.bounce_rate_7d = round(bounced / sent, 4) if sent else 0.0
    sender.health_checked_at = now()
    over = sent >= MIN_VOLUME and (
        sender.unsub_rate_7d > UNSUB_THRESHOLD or sender.complaint_rate_7d > COMPLAINT_THRESHOLD
    )
    if over and act and sender.health != SenderHealth.SUSPENDED:
        sender.health = str(SenderHealth.SUSPENDED)
        running = (
            await session.scalars(
                select(Campaign).where(
                    Campaign.sender_id == sender.id, Campaign.status == CampaignStatus.RUNNING
                )
            )
        ).all()
        for c in running:
            try:
                await pause(services, session, tenant_id, c, PauseReason.SENDER_HEALTH)
            except Problem:
                continue
        recipients = await admin_ids(services, tenant_id) + (
            [sender.owner_id] if sender.owner_id else []
        )
        notify(
            session,
            tenant_id,
            recipients,
            "sender_suspended",
            params={
                "name": sender.name,
                "unsubscribes": sender.unsub_rate_7d,
                "complaints": sender.complaint_rate_7d,
            },
            link="/settings/senders",
        )
        audit(
            session,
            tenant_id,
            None,
            "sender.suspended",
            sender.id,
            unsub_rate=sender.unsub_rate_7d,
            complaint_rate=sender.complaint_rate_7d,
        )
    return SenderHealth(sender.health)


async def list_templates(ctx: Ctx) -> list[TemplateOut]:
    rows = await ctx.session.scalars(
        select(MessageTemplate).order_by(MessageTemplate.created_at.desc())
    )
    return [TemplateOut.model_validate(t) for t in rows.all()]


def _lint_template(t: MessageTemplate) -> None:
    report = lint(t.body, channel=Channel(t.channel), kind=TemplateKind(t.kind), subject=t.subject)
    t.variables = sorted(variables_in(f"{t.subject or ''} {t.body}"))
    t.required_blocks = list(REQUIRED_BLOCKS) if t.kind != TemplateKind.NETWORK_REQUEST else []
    t.lint_status = "passed" if report.passed else "failed"
    t.lint_report = report.as_dict()


async def create_template(ctx: Ctx, body: TemplateIn) -> TemplateOut:
    ctx.require(Action.CAMPAIGNS)
    fields = body.model_dump(mode="json")
    fields["locale"] = body.locale or await org_locale(ctx.session, ctx.org_id)
    t = MessageTemplate(
        id=new_id("tpl"),
        tenant_id=ctx.org_id,
        created_by=ctx.user_id,
        **fields,
    )
    _lint_template(t)
    ctx.session.add(t)
    await ctx.session.flush()
    await ctx.session.refresh(t)
    return TemplateOut.model_validate(t)


async def patch_template(
    ctx: Ctx, template_id: str, body: TemplatePatch, if_match: str
) -> TemplateOut:
    ctx.require(Action.CAMPAIGNS)
    t = await ctx.session.get(MessageTemplate, template_id, with_for_update={"key_share": True})
    if t is None:
        raise Problem(404, "not-found")
    check_if_match(if_match, t.version)
    for key, value in body.model_dump(exclude_unset=True).items():
        setattr(t, key, value)
    _lint_template(t)
    t.bump()
    await ctx.session.flush()
    return TemplateOut.model_validate(t)


async def lint_template(ctx: Ctx, template_id: str) -> TemplateOut:
    ctx.require(Action.CAMPAIGNS)
    t = await ctx.session.get(MessageTemplate, template_id)
    if t is None:
        raise Problem(404, "not-found")
    out = await ai_json(
        ctx.services, "template_linter", {"text": f"{t.subject or ''}\n{t.body}"}, ctx.org_id
    )
    model = [dict(v) for v in (out or {}).get("violations", []) if isinstance(v, dict)]
    report = lint(
        t.body,
        channel=Channel(t.channel),
        kind=TemplateKind(t.kind),
        subject=t.subject,
        model_violations=model,
    )
    t.lint_status = "passed" if report.passed else "failed"
    t.lint_report = report.as_dict()
    return TemplateOut.model_validate(t)
