from dataclasses import replace
from datetime import UTC, date, datetime, time, timedelta
from typing import Any

import structlog
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ahanroba_api.campaigns.lifecycle import maybe_complete, stop_active_enrollments
from ahanroba_api.container import Services
from ahanroba_api.domain import texts
from ahanroba_api.domain.enums import (
    Channel,
    EnrollmentState,
    PreferenceSource,
    PreferenceState,
    ReplyClass,
    TaskKind,
    TimelineKind,
)
from ahanroba_api.domain.replies import (
    Classification,
    UnclearDateError,
    date_field,
    effects_for,
    explicit_return,
    from_model,
    reconcile,
)
from ahanroba_api.models import (
    Campaign,
    ContactPoint,
    ContactPreference,
    Enrollment,
    Reply,
    TalentRecord,
    Task,
)
from ahanroba_api.services import contactability as cty
from ahanroba_api.services import stages as stages_svc
from ahanroba_api.services.core import (
    add_timeline,
    emit,
    notify,
    now,
    org_locale,
    org_settings,
    retention_policy,
)
from ahanroba_common.events import CampaignReplied
from ahanroba_common.ids import new_id
from ahanroba_common.platform import CoreError, CoreUnavailable

log = structlog.get_logger()
MAX_OOO_DAYS = 120


async def classify(services: Services, text: str, org_id: str) -> Classification:
    model: Classification | None = None
    try:
        out, _ = await services.platform.chat_json(
            "prompts/ahanroba/reply_classifier", {"text": text}, org_id=org_id
        )
        model = from_model(out)
    except CoreError, CoreUnavailable, ValueError:
        model = None
    return await _with_return_date(services, text, org_id, reconcile(model, text))


async def _with_return_date(
    services: Services, text: str, org_id: str, result: Classification
) -> Classification:
    if result.klass != ReplyClass.AUTO_REPLY or result.needs_review or not text:
        return result
    try:
        returned = await return_date(services, text, org_id, result.return_date)
    except UnclearDateError:
        return replace(result, return_date=None, needs_review=True)
    return replace(result, return_date=returned)


async def return_date(
    services: Services, text: str, org_id: str, hint: date | None = None
) -> date | None:
    today = now().date()
    stated = explicit_return(text, today)
    if stated and hint and stated != hint:
        raise UnclearDateError
    found = stated or hint
    if found is None:
        try:
            out, _ = await services.platform.chat_json(
                "prompts/ahanroba/ooo_date_extractor", {"text": text}, org_id=org_id
            )
        except CoreError, CoreUnavailable, ValueError:
            return None
        found = date_field(out, "return_date")
    if found is None or found <= today or found > today + timedelta(days=MAX_OOO_DAYS):
        return None
    return found


async def opt_out(
    services: Services,
    session: AsyncSession,
    tenant_id: str,
    talent_id: str,
    channel: str | None,
    source: PreferenceSource,
) -> None:
    session.add(
        ContactPreference(
            id=new_id("cpf"),
            tenant_id=tenant_id,
            talent_id=talent_id,
            channel=channel,
            state=str(PreferenceState.OPTED_OUT),
            source=str(source),
        )
    )
    points = (
        await session.scalars(select(ContactPoint).where(ContactPoint.talent_id == talent_id))
    ).all()
    for cp in points:
        ch = "email" if cp.type == "email" else "sms" if cp.type == "phone" else None
        if ch is None or (channel is not None and ch != channel):
            continue
        try:
            await services.platform.suppress(tenant_id, ch, cp.value_hash, str(source))
        except CoreError, CoreUnavailable:
            log.warning("suppress_failed", talent_id=talent_id)
    await stop_active_enrollments(
        services,
        session,
        tenant_id,
        [talent_id],
        "unsubscribed",
        state=EnrollmentState.UNSUBSCRIBED,
    )
    locale = await org_locale(session, tenant_id)
    await add_timeline(
        session,
        tenant_id,
        talent_id,
        TimelineKind.UNSUBSCRIBED,
        summary=(
            texts.text("timeline.unsubscribed", locale, channel=channel)
            if channel
            else texts.text("timeline.unsubscribed_all", locale)
        ),
        meta={"source": str(source)},
    )


async def snooze(
    session: AsyncSession, tenant_id: str, talent_id: str, until: datetime, source: PreferenceSource
) -> None:
    session.add(
        ContactPreference(
            id=new_id("cpf"),
            tenant_id=tenant_id,
            talent_id=talent_id,
            channel=None,
            state=str(PreferenceState.SNOOZED),
            until=until,
            source=str(source),
        )
    )
    record = await session.get(TalentRecord, talent_id)
    if record is not None:
        record.snooze_until = until


async def apply(
    services: Services,
    session: AsyncSession,
    tenant_id: str,
    *,
    talent_id: str,
    enrollment: Enrollment | None,
    campaign: Campaign | None,
    channel: str,
    c: Classification,
    body: str | None,
    core_message_id: str | None,
    assignee_id: str | None = None,
) -> Reply:
    current = now()
    settings, _ = await org_settings(session, tenant_id)
    reply = Reply(
        id=new_id("rep"),
        tenant_id=tenant_id,
        core_message_id=core_message_id,
        enrollment_id=enrollment.id if enrollment else None,
        campaign_id=campaign.id if campaign else None,
        talent_id=talent_id,
        channel=channel,
        class_=str(c.klass),
        confidence=c.confidence,
        classifier_source=c.source,
        needs_review=c.needs_review,
        snooze_until=datetime.combine(c.snooze_until, time(9), UTC) if c.snooze_until else None,
        body=body,
        assignee_id=campaign.owner_id if campaign else assignee_id,
        received_at=current,
    )
    session.add(reply)
    effects = effects_for(c, current)
    if c.klass == ReplyClass.NOT_NOW and c.snooze_until is None:
        effects = replace(
            effects, snooze_until=current + timedelta(days=30 * settings.not_now_default_months)
        )
    policy = await retention_policy(session, tenant_id)
    await add_timeline(
        session,
        tenant_id,
        talent_id,
        TimelineKind.REPLY,
        summary=texts.text(f"reply.{c.klass}", settings.locale),
        ref=reply.id,
        meta={"class": str(c.klass), "campaign_id": campaign.id if campaign else None},
        retention=policy,
    )
    await stages_svc.on_reply(session, tenant_id, talent_id, c.klass)
    if enrollment is not None and campaign is not None:
        if effects.stop_sequence:
            enrollment.state = str(
                EnrollmentState.UNSUBSCRIBED
                if c.klass == ReplyClass.UNSUBSCRIBE
                else EnrollmentState.REPLIED
            )
            enrollment.stopped_reason = str(c.klass)
            if campaign.core_sequence_id and enrollment.core_enrollment_id:
                try:
                    await services.platform.stop_enrollment(
                        campaign.core_sequence_id,
                        enrollment.core_enrollment_id,
                        f"reply:{c.klass}",
                        org_id=tenant_id,
                    )
                except CoreError, CoreUnavailable:
                    log.warning("stop_enrollment_failed", enrollment_id=enrollment.id)
        elif (
            not c.needs_review
            and services.settings.can_send
            and campaign.core_sequence_id
            and enrollment.core_enrollment_id
        ):
            not_before = (
                datetime.combine(effects.shift_next_step_to, time(9), UTC).isoformat()
                if effects.shift_next_step_to
                else None
            )
            try:
                await services.platform.resume_enrollment(
                    campaign.core_sequence_id,
                    enrollment.core_enrollment_id,
                    not_before,
                    org_id=tenant_id,
                )
            except CoreError, CoreUnavailable:
                log.warning("resume_enrollment_failed", enrollment_id=enrollment.id)
    if effects.opt_out_all:
        await opt_out(services, session, tenant_id, talent_id, None, PreferenceSource.REPLY)
    if effects.snooze_until is not None:
        await snooze(session, tenant_id, talent_id, effects.snooze_until, PreferenceSource.REPLY)
    if c.klass == ReplyClass.INTERESTED:
        session.add(
            ContactPreference(
                id=new_id("cpf"),
                tenant_id=tenant_id,
                talent_id=talent_id,
                channel=None,
                state=str(PreferenceState.OPTED_IN),
                source=str(PreferenceSource.REPLY),
            )
        )
    owner = campaign.owner_id if campaign else assignee_id
    if effects.task is not None and owner:
        title_key = {
            TaskKind.FOLLOW_UP: "task.follow_up_interested"
            if c.klass == ReplyClass.INTERESTED
            else "task.review_reply",
            TaskKind.REMINDER: "task.not_now",
        }.get(effects.task, "task.follow_up")
        title = texts.text(title_key, settings.locale)
        due = effects.snooze_until if effects.task == TaskKind.REMINDER else current
        session.add(
            Task(
                id=new_id("task"),
                tenant_id=tenant_id,
                talent_id=talent_id,
                assignee_id=owner,
                kind=str(effects.task),
                title=title,
                due_at=due,
                source_ref=reply.id,
            )
        )
    if c.klass == ReplyClass.INTERESTED and owner:
        record = await session.get(TalentRecord, talent_id)
        name = record.display_name if record else talent_id
        notify(
            session,
            tenant_id,
            [owner],
            "reply_interested",
            params={"name": name, "campaign": campaign.name if campaign else None},
            link="/inbox",
        )
    if campaign is not None and enrollment is not None:
        emit(
            session,
            "ahanroba.campaign.replied",
            CampaignReplied(
                campaign_id=campaign.id,
                enrollment_id=enrollment.id,
                talent_id=talent_id,
                channel=channel,
                reply_class=str(c.klass),
                replied_at=current,
            ),
            tenant_id=tenant_id,
            key=talent_id,
        )
    await session.flush()
    await cty.recompute(session, tenant_id, [talent_id])
    if campaign is not None:
        await maybe_complete(session, campaign.id)
    return reply


async def handle_inbound(
    services: Services, session: AsyncSession, tenant_id: str, data: dict[str, Any]
) -> Reply | None:
    message_id = str(data.get("message_id") or "")
    if message_id and await session.scalar(
        select(Reply.id).where(Reply.core_message_id == message_id)
    ):
        return None
    enrollment = (
        await session.get(Enrollment, data.get("enrollment_ref"))
        if data.get("enrollment_ref")
        else None
    )
    campaign = await session.get(Campaign, enrollment.campaign_id) if enrollment else None
    record = None
    if enrollment is None:
        ref = data.get("ref")
        record = await session.get(TalentRecord, ref) if isinstance(ref, str) else None
        if record is None or record.tenant_id != tenant_id:
            return None
    talent_id = enrollment.talent_id if enrollment else record.id if record else ""
    try:
        message = await services.platform.get_message(message_id, org_id=tenant_id)
        text = str(message.get("text") or "")
    except CoreError, CoreUnavailable:
        text = ""
    if data.get("kind") == "auto_reply":
        header = Classification(ReplyClass.AUTO_REPLY, 1.0, source="header")
        c = await _with_return_date(services, text, tenant_id, reconcile(header, text))
    else:
        c = await classify(services, text, tenant_id) if text else reconcile(None, "")
    return await apply(
        services,
        session,
        tenant_id,
        talent_id=talent_id,
        enrollment=enrollment,
        campaign=campaign,
        channel=str(data.get("channel") or (enrollment.channel if enrollment else "email")),
        c=c,
        body=text or None,
        core_message_id=message_id or None,
        assignee_id=record.owner_id if record else None,
    )


async def handle_complaint(session: AsyncSession, tenant_id: str, data: dict[str, Any]) -> None:
    from ahanroba_api.models import OutboundMessage

    message_id = str(data.get("message_id"))
    if await session.get(OutboundMessage, message_id) is None:
        await handle_delivery(session, tenant_id, data, failed=False)
        await session.flush()
    row = await session.get(OutboundMessage, message_id)
    if row is not None:
        row.status = "complained"


async def handle_delivery(
    session: AsyncSession, tenant_id: str, data: dict[str, Any], failed: bool
) -> None:
    from ahanroba_api.models import OutboundMessage

    enrollment = (
        await session.get(Enrollment, data.get("enrollment_ref"))
        if data.get("enrollment_ref")
        else None
    )
    message_id = str(data.get("message_id"))
    if await session.get(OutboundMessage, message_id) is not None:
        return
    campaign = await session.get(Campaign, enrollment.campaign_id) if enrollment else None
    status = (
        "bounced"
        if failed and data.get("bounce") == "hard"
        else ("failed" if failed else "delivered")
    )
    session.add(
        OutboundMessage(
            id=message_id,
            tenant_id=tenant_id,
            campaign_id=campaign.id if campaign else None,
            enrollment_id=enrollment.id if enrollment else None,
            talent_id=enrollment.talent_id if enrollment else None,
            sender_id=campaign.sender_id if campaign else None,
            step=data.get("step"),
            channel=str(data.get("channel") or "email"),
            kind="campaign" if campaign else "direct",
            status=status,
        )
    )
    if enrollment is None:
        return
    if status == "delivered":
        enrollment.last_step = max(enrollment.last_step, int(data.get("step") or 0))
        await stages_svc.on_delivered(session, tenant_id, enrollment.talent_id)
        await add_timeline(
            session,
            tenant_id,
            enrollment.talent_id,
            TimelineKind.MESSAGE_SENT,
            summary=texts.text(
                "timeline.campaign_step",
                await org_locale(session, tenant_id),
                step=int(data.get("step") or 0),
                campaign=campaign.name if campaign else "",
            ),
            ref=campaign.id if campaign else None,
            meta={"channel": data.get("channel")},
        )
    elif status == "bounced":
        enrollment.state = str(EnrollmentState.BOUNCED)
        enrollment.stopped_reason = "hard_bounce"
        kind = "email" if data.get("channel") == Channel.EMAIL else "phone"
        for cp in (
            await session.scalars(
                select(ContactPoint).where(
                    ContactPoint.talent_id == enrollment.talent_id, ContactPoint.type == kind
                )
            )
        ).all():
            cp.bounced = True
        await session.flush()
        await cty.recompute(session, tenant_id, [enrollment.talent_id])
    elif data.get("reason") == "suppressed":
        enrollment.state = str(EnrollmentState.UNSUBSCRIBED)
        enrollment.stopped_reason = "suppressed"
    if campaign is not None:
        await maybe_complete(session, campaign.id)
