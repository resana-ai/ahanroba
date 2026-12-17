from collections.abc import Sequence
from datetime import date, timedelta
from typing import Any

import structlog
from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from ahanroba_api.campaigns import messages as msg
from ahanroba_api.campaigns.capacity import check_capacity
from ahanroba_api.container import Services
from ahanroba_api.domain.audience import in_kadr
from ahanroba_api.domain.enums import (
    CHANNEL_CONTACT,
    TERMINAL_ENROLLMENT,
    CampaignGoal,
    CampaignStatus,
    Channel,
    ContactState,
    EnrollmentState,
    PauseReason,
)
from ahanroba_api.domain.schedule import official_holidays, stagger, warmup_cap
from ahanroba_api.models import (
    Campaign,
    CampaignStep,
    ContactPoint,
    Enrollment,
    PreferenceToken,
    Sender,
    TalentRecord,
)
from ahanroba_api.services import contactability as cty
from ahanroba_api.services.core import (
    audit,
    notify,
    now,
    org_settings,
    require_outreach_allowed,
    user_settings,
)
from ahanroba_common.crypto import hash_token, new_token
from ahanroba_common.errors import Problem
from ahanroba_common.ids import new_id
from ahanroba_common.jalali import jalali_year
from ahanroba_common.platform import CoreError, CoreUnavailable

log = structlog.get_logger()
TOKEN_TTL = timedelta(days=365)


async def holidays(services: Services) -> frozenset[date]:
    year = jalali_year(now().date())
    return official_holidays((year, year + 1))


async def issue_token(
    session: AsyncSession,
    tenant_id: str,
    talent_id: str,
    *,
    campaign_id: str | None,
    enrollment_id: str | None,
    channel: str | None,
    purpose: str = "preferences",
) -> str:
    token = new_token(24)
    session.add(
        PreferenceToken(
            id=new_id("cpf"),
            tenant_id=tenant_id,
            talent_id=talent_id,
            token_hash=hash_token(token),
            campaign_id=campaign_id,
            enrollment_id=enrollment_id,
            channel=channel,
            purpose=purpose,
            expires_at=now() + TOKEN_TTL,
        )
    )
    return token


def preference_path(token: str, locale: str = "en") -> str:
    return f"/fa/p/{token}" if locale == "fa" else f"/p/{token}"


def link_set(public_url: str, token: str, locale: str = "en") -> dict[str, str]:
    base = public_url.rstrip("/")
    tap = f"{base}/api/v1/public/r/{token}"
    return {
        "preference_url": f"{base}{preference_path(token, locale)}",
        "unsubscribe_url": f"{tap}?a=unsubscribe",
        "list_unsubscribe_url": f"{base}/api/v1/public/preferences/{token}/unsubscribe",
        "interested_url": f"{tap}?a=interested",
        "not_now_url": f"{tap}?a=not_now",
    }


async def start(services: Services, session: AsyncSession, tenant_id: str, c: Campaign) -> None:
    services.settings.require_sender()
    await require_outreach_allowed(session, tenant_id)
    await check_capacity(services, session, tenant_id, c.id)
    steps = list(
        (
            await session.scalars(
                select(CampaignStep)
                .where(CampaignStep.campaign_id == c.id)
                .order_by(CampaignStep.order)
            )
        ).all()
    )
    enrollments = list(
        (
            await session.scalars(
                select(Enrollment)
                .where(Enrollment.campaign_id == c.id, Enrollment.state == EnrollmentState.QUEUED)
                .order_by(Enrollment.id)
                .with_for_update()
            )
        ).all()
    )
    ids = [e.talent_id for e in enrollments]
    verdicts = await cty.recompute(session, tenant_id, ids)
    goal = CampaignGoal(c.goal)
    settings, _ = await org_settings(session, tenant_id)
    sender = await session.get(Sender, c.sender_id) if c.sender_id else None
    daily_cap = (
        min(sender.daily_cap, warmup_cap(sender.warmup_stage))
        if sender and sender.type == "mailbox"
        else (sender.daily_cap if sender else 50)
    )
    window = msg.window_from(settings, await holidays(services))
    records = {
        r.id: r
        for r in (await session.scalars(select(TalentRecord).where(TalentRecord.id.in_(ids)))).all()
    }
    contacts: dict[str, dict[str, ContactPoint]] = {}
    for cp in (
        await session.scalars(
            select(ContactPoint).where(
                ContactPoint.talent_id.in_(ids), ContactPoint.bounced.is_(False)
            )
        )
    ).all():
        contacts.setdefault(cp.talent_id, {}).setdefault(cp.type, cp)
    us, _ = await user_settings(session, tenant_id, c.owner_id)
    org = await msg.org_name(services, tenant_id, c.locale)
    rc = msg.RenderContext(
        org=org,
        role_title=c.role_title or "",
        signature=us.signature or settings.org_signature or org,
        locale=c.locale,
        preview_url=f"{services.settings.public_url}/p/preview",
    )
    provs = await msg.primary_provenance(session, ids)
    sendable: list[Enrollment] = []
    planned = {step.channel for step in steps}
    allowed_by_id: dict[str, list[str]] = {}
    for e in enrollments:
        v = verdicts.get(e.talent_id, {})
        allowed = [
            ch
            for ch, verdict in v.items()
            if ch in planned
            and (
                verdict.state == ContactState.ALLOWED
                or (
                    goal == CampaignGoal.RE_PERMISSION
                    and verdict.state == ContactState.RE_PERMISSION_ONLY
                )
            )
        ]
        if e.channel not in allowed:
            e.state = str(EnrollmentState.STOPPED)
            e.stopped_reason = v[e.channel].reason if e.channel in v else "not_contactable"
            e.next_step_at = None
            e.personal_line = None
            e.personalized_preview = None
            continue
        allowed_by_id[e.id] = allowed
        sendable.append(e)
    pending = [e for e in sendable if e.personal_line is None]
    if pending:
        lines = await msg.personal_lines(
            services,
            [records[e.talent_id] for e in pending],
            tenant_id,
            c.locale,
            c.personalization_overrides or {},
        )
        for e in pending:
            e.personal_line, e.personal_line_source = lines[e.talent_id]
            step = next((s for s in steps if s.channel == e.channel), steps[0])
            _, e.personalized_preview = msg.render_step(
                step,
                msg.variables(
                    records[e.talent_id],
                    e.personal_line,
                    msg.provenance_for(provs.get(e.talent_id), rc.org, c.locale),
                    rc,
                ),
            )
    times = stagger(window, now(), len(sendable), max(daily_cap, 1)) if sendable else []
    payload_enrollments: list[dict[str, Any]] = []
    for e, at in zip(sendable, times, strict=True):
        record = records[e.talent_id]
        token = await issue_token(
            session, tenant_id, e.talent_id, campaign_id=c.id, enrollment_id=e.id, channel=e.channel
        )
        links = link_set(services.settings.public_url, token, c.locale)
        vars_ = msg.variables(
            record,
            e.personal_line or "",
            msg.provenance_for(provs.get(record.id), rc.org, c.locale),
            rc,
            links,
        )
        to: dict[str, str] = {}
        hashes: dict[str, str] = {}
        allowed_channels = allowed_by_id[e.id]
        for ch in allowed_channels:
            point = contacts.get(e.talent_id, {}).get(CHANNEL_CONTACT[Channel(ch)])
            if point is not None:
                to["email" if ch == "email" else "phone"] = services.cipher.decrypt(
                    tenant_id, point.value_encrypted
                )
                hashes[ch] = point.value_hash
        payload_enrollments.append(
            {
                "ref": e.id,
                "to": to,
                "contact_hashes": hashes,
                "variables": vars_,
                "channels": allowed_channels,
                "not_before": at.isoformat(),
            }
        )
        e.next_step_at = at
    sequence_id: str | None = None
    if payload_enrollments:
        try:
            created = await services.platform.create_sequence(
                {
                    "org_id": tenant_id,
                    "product": "ahanroba",
                    "ref": c.id,
                    "sender": {
                        "type": sender.type if sender else "resana_domain",
                        "address": sender.address if sender else None,
                        "display_name": rc.signature.split("\n")[0],
                        "daily_cap": daily_cap,
                    },
                    "send_window": window.contract(settings.skip_holidays),
                    "stop_on_reply": True,
                    "steps": [
                        {
                            "order": s.order,
                            "channel": s.channel,
                            "delay_days": s.delay_days,
                            "subject": s.subject,
                            "body": s.body,
                        }
                        for s in steps
                    ],
                    "enrollments": payload_enrollments,
                    "open_tracking": settings.open_tracking,
                },
                org_id=tenant_id,
                key=f"sequence:{c.id}",
            )
        except (CoreError, CoreUnavailable) as exc:
            raise Problem(503, "core-unavailable") from exc
        sequence_id = str(created["sequence_id"])
        core_ids = {str(x["ref"]): str(x["enrollment_id"]) for x in created.get("enrollments", [])}
        for e in sendable:
            e.core_enrollment_id = core_ids.get(e.id)
            e.state = str(EnrollmentState.ACTIVE)
        await session.execute(
            update(TalentRecord)
            .where(TalentRecord.id.in_([e.talent_id for e in sendable]))
            .values(last_campaign_at=now())
        )
    c.core_sequence_id = sequence_id
    c.status = str(CampaignStatus.RUNNING if sendable else CampaignStatus.COMPLETED)
    c.launched_at = now()
    if not sendable:
        c.completed_at = now()
    c.bump()
    await session.flush()
    audit(
        session,
        tenant_id,
        None,
        "campaign.started",
        c.id,
        enrolled=len(sendable),
        sequence_id=sequence_id,
    )


async def on_approval(
    services: Services, session: AsyncSession, tenant_id: str, data: dict[str, Any]
) -> None:
    if data.get("kind") != "campaign_launch":
        return
    c = await session.scalar(
        select(Campaign)
        .where(Campaign.id == data.get("subject_ref"))
        .with_for_update(key_share=True)
    )
    if (
        c is None
        or c.status != CampaignStatus.PENDING_APPROVAL
        or c.approval_ref != data.get("approval_id")
    ):
        return
    decision = data.get("decision")
    if decision == "approved" and services.settings.can_send:
        try:
            await start(services, session, tenant_id, c)
        except Problem as exc:
            if exc.slug != "quota-exceeded":
                raise
            c.status = str(CampaignStatus.DRAFT)
            c.approval_ref = None
            await session.execute(
                delete(Enrollment).where(
                    Enrollment.campaign_id == c.id, Enrollment.state == EnrollmentState.QUEUED
                )
            )
            c.bump()
            audit(session, tenant_id, None, "campaign.quota_exceeded", c.id)
            return
        notify(
            session,
            tenant_id,
            [c.owner_id],
            "campaign_approved",
            params={"name": c.name},
            link=f"/campaigns/{c.id}",
        )
    else:
        c.status = str(CampaignStatus.DRAFT)
        c.approval_ref = None
        await session.execute(
            delete(Enrollment).where(
                Enrollment.campaign_id == c.id, Enrollment.state == EnrollmentState.QUEUED
            )
        )
        c.bump()
        if decision == "approved":
            audit(session, tenant_id, None, "campaign.sender_unavailable", c.id)
            return
        notify(
            session,
            tenant_id,
            [c.owner_id],
            "campaign_rejected",
            key=(
                "campaign_changes_requested"
                if decision == "changes_requested"
                else "campaign_rejected"
            ),
            params={"name": c.name},
            link=f"/campaigns/{c.id}",
        )
    audit(session, tenant_id, data.get("decided_by"), f"campaign.approval_{decision}", c.id)


async def pause(
    services: Services, session: AsyncSession, tenant_id: str, c: Campaign, reason: PauseReason
) -> None:
    if c.status != CampaignStatus.RUNNING:
        raise Problem(409, "invalid-state", status_now=c.status)
    if c.core_sequence_id:
        try:
            await services.platform.update_sequence(c.core_sequence_id, "paused", org_id=tenant_id)
        except (CoreError, CoreUnavailable) as exc:
            raise Problem(503, "core-unavailable") from exc
    c.status = str(CampaignStatus.PAUSED)
    c.pause_reason = str(reason)
    c.bump()


async def resume(
    services: Services, session: AsyncSession, tenant_id: str, c: Campaign, *, admin: bool
) -> None:
    if c.status != CampaignStatus.PAUSED:
        raise Problem(409, "invalid-state", status_now=c.status)
    if c.pause_reason == PauseReason.SENDER_HEALTH and not admin:
        raise Problem(
            403, "forbidden", detail="Only an admin can resume after a sender-health stop"
        )
    services.settings.require_sender()
    await require_outreach_allowed(session, tenant_id)
    await check_capacity(services, session, tenant_id, c.id)
    sender = await session.get(Sender, c.sender_id) if c.sender_id else None
    if sender is not None and sender.health == "suspended":
        raise Problem(423, "sender-suspended", sender_id=sender.id)
    if c.core_sequence_id:
        try:
            await services.platform.update_sequence(c.core_sequence_id, "active", org_id=tenant_id)
        except (CoreError, CoreUnavailable) as exc:
            raise Problem(503, "core-unavailable") from exc
    c.status = str(CampaignStatus.RUNNING)
    c.pause_reason = None
    c.bump()


async def cancel(services: Services, session: AsyncSession, tenant_id: str, c: Campaign) -> None:
    if c.status in {CampaignStatus.COMPLETED, CampaignStatus.CANCELLED}:
        raise Problem(409, "invalid-state", status_now=c.status)
    if c.core_sequence_id and c.status in {CampaignStatus.RUNNING, CampaignStatus.PAUSED}:
        try:
            await services.platform.update_sequence(
                c.core_sequence_id, "cancelled", org_id=tenant_id
            )
        except (CoreError, CoreUnavailable) as exc:
            raise Problem(503, "core-unavailable") from exc
    await session.execute(
        update(Enrollment)
        .where(
            Enrollment.campaign_id == c.id,
            Enrollment.state.in_([EnrollmentState.QUEUED, EnrollmentState.ACTIVE]),
        )
        .values(state=str(EnrollmentState.STOPPED), stopped_reason="campaign_cancelled")
    )
    c.status = str(CampaignStatus.CANCELLED)
    c.completed_at = now()
    c.bump()


async def stop_active_enrollments(
    services: Services,
    session: AsyncSession,
    tenant_id: str,
    talent_ids: Sequence[str],
    reason: str,
    *,
    state: EnrollmentState = EnrollmentState.STOPPED,
) -> int:
    rows = (
        await session.execute(
            select(Enrollment, Campaign.core_sequence_id)
            .join(Campaign, Campaign.id == Enrollment.campaign_id)
            .where(
                Enrollment.talent_id.in_(list(talent_ids)),
                Enrollment.state.in_([EnrollmentState.QUEUED, EnrollmentState.ACTIVE]),
            )
            .order_by(Enrollment.id)
            .with_for_update(of=Enrollment)
            .execution_options(populate_existing=True)
        )
    ).all()
    for e, sequence_id in rows:
        if e.state == EnrollmentState.ACTIVE and sequence_id and e.core_enrollment_id:
            try:
                await services.platform.stop_enrollment(
                    sequence_id, e.core_enrollment_id, reason, org_id=tenant_id
                )
            except CoreError, CoreUnavailable:
                log.warning("stop_enrollment_failed", enrollment_id=e.id)
        e.state = str(state)
        e.stopped_reason = reason
        e.next_step_at = None
        e.personal_line = None
        e.personalized_preview = None
    return len(rows)


async def maybe_complete(session: AsyncSession, campaign_id: str) -> None:
    c = await session.get(Campaign, campaign_id)
    if c is None or c.status != CampaignStatus.RUNNING:
        return
    open_count = await session.scalar(
        select(func.count())
        .select_from(Enrollment)
        .where(
            Enrollment.campaign_id == campaign_id,
            Enrollment.state.notin_([str(s) for s in TERMINAL_ENROLLMENT]),
        )
    )
    if not open_count:
        c.status = str(CampaignStatus.COMPLETED)
        c.completed_at = now()
        c.bump()


async def _held_by_kadr(session: AsyncSession, tenant_id: str, ids: set[str]) -> set[str]:
    settings, _ = await org_settings(session, tenant_id)
    if not settings.kadr_enabled:
        return set()
    rows = await session.execute(
        select(TalentRecord.id, TalentRecord.kadr_candidate_ref, TalentRecord.kadr_status).where(
            TalentRecord.id.in_(ids)
        )
    )
    return {tid for tid, ref, status in rows.all() if in_kadr(ref, status)}


async def recheck_due(
    services: Services,
    session: AsyncSession,
    tenant_id: str,
    horizon: timedelta = timedelta(hours=2),
) -> int:
    rows = (
        await session.execute(
            select(Enrollment, Campaign)
            .join(Campaign, Campaign.id == Enrollment.campaign_id)
            .where(
                Enrollment.state == EnrollmentState.ACTIVE,
                Campaign.status == CampaignStatus.RUNNING,
            )
        )
    ).all()
    if not rows:
        return 0
    verdicts = await cty.recompute(session, tenant_id, [e.talent_id for e, _ in rows])
    in_pipeline = await _held_by_kadr(session, tenant_id, {e.talent_id for e, _ in rows})
    stopped = 0
    for e, c in rows:
        v = verdicts.get(e.talent_id, {}).get(e.channel)
        ok = v is not None and (
            v.state == ContactState.ALLOWED
            or v.reason == "contacted_last_30_days"
            or (c.goal == CampaignGoal.RE_PERMISSION and v.state == ContactState.RE_PERMISSION_ONLY)
        )
        reason = v.reason if v else "not_contactable"
        if e.talent_id in in_pipeline:
            ok, reason = False, "kadr_active_pipeline"
        if not ok:
            if c.core_sequence_id and e.core_enrollment_id:
                try:
                    await services.platform.stop_enrollment(
                        c.core_sequence_id,
                        e.core_enrollment_id,
                        reason,
                        org_id=tenant_id,
                    )
                except CoreError, CoreUnavailable:
                    continue
            e.state = str(EnrollmentState.STOPPED)
            e.stopped_reason = reason
            stopped += 1
    for c_id in {c.id for _, c in rows}:
        await maybe_complete(session, c_id)
    return stopped
