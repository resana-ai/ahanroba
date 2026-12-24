import re
from datetime import UTC, date, datetime, timedelta
from typing import Any

import structlog
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ahanroba_common.events import Topics
from ahanroba_common.ids import new_id
from ahanroba_common.normalize import normalize_phone
from resana_core.container import Services
from resana_core.models import (
    Connection,
    Enrollment,
    HolidayOverride,
    Message,
    Sequence,
    Suppression,
    UsageRecord,
)
from resana_core.outbox import emit
from resana_core.security import SecretBox, utcnow
from resana_core.services import sendwindow
from resana_core.services.mailer import MailRejected, MailUnavailable, Outgoing, SmtpTarget
from resana_core.services.sms import SmsRejected, SmsUnavailable

log = structlog.get_logger()
_VAR = re.compile(r"\{\{\s*([a-z_]+)\s*\}\}")
DEFAULT_DAILY_CAP = 200
BATCH = 50


class CommsError(Exception):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def render(text: str, variables: dict[str, Any]) -> str:
    return _VAR.sub(lambda m: str(variables.get(m.group(1), "")), text or "")


def refs(message: Message) -> dict[str, Any]:
    return {
        "message_id": message.id,
        "org_id": message.org_id,
        "channel": message.channel,
        "sequence_id": message.sequence_id,
        "enrollment_id": message.enrollment_id,
        "enrollment_ref": message.enrollment_ref,
        "step": message.step,
        "ref": message.ref,
    }


async def suppressed(
    session: AsyncSession, org_id: str | None, channel: str, contact_hash: str | None
) -> bool:
    if not org_id or not contact_hash:
        return False
    row = await session.get(Suppression, (org_id, channel, contact_hash))
    return row is not None


async def suppress(
    session: AsyncSession, org_id: str, channel: str | None, contact_hash: str, reason: str
) -> list[str]:
    channels = ["email", "sms"] if channel in (None, "all") else [str(channel)]
    for ch in channels:
        if await session.get(Suppression, (org_id, ch, contact_hash)) is None:
            session.add(
                Suppression(org_id=org_id, channel=ch, contact_hash=contact_hash, reason=reason)
            )
    enrollments = (
        await session.scalars(
            select(Enrollment).where(Enrollment.org_id == org_id, Enrollment.status == "active")
        )
    ).all()
    for enr in enrollments:
        if contact_hash in (enr.contact_hashes or {}).values():
            enr.status = "stopped"
            enr.stopped_reason = "suppressed"
    return channels


async def _target(
    svc: Services, session: AsyncSession, org_id: str | None, address: str | None
) -> tuple[SmtpTarget | None, str, str | None]:
    if org_id and address:
        conn = await session.scalar(
            select(Connection).where(
                Connection.org_id == org_id,
                Connection.address == address,
                Connection.kind == "mailbox",
                Connection.status == "connected",
            )
        )
        if conn is not None:
            return (
                SmtpTarget(
                    conn.host,
                    conn.port,
                    conn.username or None,
                    svc.box.open(conn.secret, f"connection:{conn.id}") if conn.secret else None,
                    conn.security,
                ),
                conn.address,
                conn.display_name,
            )
    default_from = svc.settings.mail_from
    addr = (
        default_from.rsplit("<", 1)[-1].rstrip(">").strip() if "<" in default_from else default_from
    )
    return None, addr, None


def _fail(session: AsyncSession, message: Message, reason: str, bounce: str | None = None) -> None:
    message.status = "bounced" if bounce == "hard" else "failed"
    message.error = reason[:200]
    emit(
        session,
        "core.message.failed",
        {**refs(message), "reason": reason[:120], "bounce": bounce},
        topic=Topics.CORE_MESSAGE,
        org_id=message.org_id,
        subject=message.id,
    )


async def deliver(
    svc: Services, session: AsyncSession, message: Message, sender: dict[str, Any] | None = None
) -> Message:
    hashes = message.contact_hashes or {}
    if await suppressed(session, message.org_id, message.channel, hashes.get(message.channel)):
        message.status = "suppressed"
        emit(
            session,
            "core.message.failed",
            {**refs(message), "reason": "suppressed", "bounce": None},
            topic=Topics.CORE_MESSAGE,
            org_id=message.org_id,
            subject=message.id,
        )
        return message
    to = svc.box.open(message.recipient, "recipient") if message.recipient else ""
    if message.channel == "email":
        target, from_address, display = await _target(
            svc, session, message.org_id, (sender or {}).get("address")
        )
        domain = svc.settings.inbound_domain
        headers = tuple(
            (k, v)
            for k, v in (message.headers or {}).items()
            if k.lower().startswith(("list-", "x-"))
        )
        try:
            provider_ref = await svc.mailer.send(
                Outgoing(
                    to=to,
                    subject=message.subject or "",
                    text=message.body or "",
                    from_address=from_address,
                    from_name=(sender or {}).get("display_name") or display or message.from_name,
                    reply_to=f"reply+{message.id}@{domain}",
                    envelope_from=f"bounce+{message.id}@{domain}",
                    headers=headers,
                ),
                target,
            )
        except MailRejected as exc:
            _fail(session, message, f"smtp_{exc.code}", "hard" if exc.permanent else "soft")
            return message
        except MailUnavailable as exc:
            _fail(
                session,
                message,
                "email_unavailable" if "configured" in str(exc) else "smtp_unreachable",
            )
            return message
        message.from_address = from_address
        message.provider_ref = provider_ref
    elif message.channel == "sms":
        try:
            result = await svc.sms.send(normalize_phone(to) or to, message.body or "")
        except SmsRejected as exc:
            _fail(session, message, f"sms_rejected:{exc}", "hard")
            return message
        except SmsUnavailable:
            _fail(session, message, "sms_unavailable")
            return message
        message.provider_ref = result.provider_ref
        message.segments = result.segments
        session.add(
            UsageRecord(
                id=new_id("use"),
                org_id=message.org_id or "resana",
                product=message.product,
                unit="comms.sms_segment",
                quantity=result.segments,
                idempotency_key=f"sms:{message.id}",
            )
        )
    else:
        raise CommsError("unsupported-channel")
    now = utcnow()
    message.status = "delivered"
    message.sent_at = now
    message.delivered_at = now
    emit(
        session,
        "core.message.delivered",
        refs(message),
        topic=Topics.CORE_MESSAGE,
        org_id=message.org_id,
        subject=message.id,
    )
    return message


async def create_message(
    svc: Services,
    session: AsyncSession,
    *,
    org_id: str | None,
    product: str,
    payload: dict[str, Any],
) -> Message:
    channel = str(payload.get("channel") or "email")
    if channel not in {"email", "sms"}:
        raise CommsError("unsupported-channel")
    to = payload.get("to") or {}
    address = to.get("email") if channel == "email" else to.get("phone")
    if not address:
        raise CommsError("missing-recipient")
    message = Message(
        id=new_id("msg"),
        org_id=org_id,
        product=product,
        direction="outbound",
        channel=channel,
        kind=payload.get("kind"),
        ref=payload.get("ref"),
        recipient=svc.box.seal(str(address), "recipient"),
        contact_hashes=dict(payload.get("contact_hashes") or {}),
        subject=payload.get("subject"),
        body=str(payload.get("body") or ""),
        headers=dict(payload.get("headers") or {}),
        from_name=payload.get("from_name"),
        status="queued",
    )
    session.add(message)
    await session.flush()
    return await deliver(
        svc,
        session,
        message,
        {"address": payload.get("from"), "display_name": payload.get("from_name")},
    )


async def create_sequence(
    session: AsyncSession, box: SecretBox, *, org_id: str, product: str, payload: dict[str, Any]
) -> Sequence:
    steps = sorted((dict(s) for s in payload.get("steps") or []), key=lambda s: int(s["order"]))
    if not steps:
        raise CommsError("missing-steps")
    seq = Sequence(
        id=new_id("seq"),
        org_id=org_id,
        product=product,
        ref=payload.get("ref"),
        status="active",
        sender=dict(payload.get("sender") or {}),
        steps=steps,
        send_window=dict(payload.get("send_window") or {}),
        stop_on_reply=bool(payload.get("stop_on_reply", True)),
    )
    session.add(seq)
    await session.flush()
    now = utcnow()
    for e in payload.get("enrollments") or []:
        due = e.get("not_before")
        session.add(
            Enrollment(
                id=new_id("cen"),
                sequence_id=seq.id,
                org_id=org_id,
                ref=str(e["ref"]),
                recipient=box.seal_json(dict(e.get("to") or {}), "enrollment"),
                contact_hashes=dict(e.get("contact_hashes") or {}),
                variables=dict(e.get("variables") or {}),
                channels=list(e["channels"]) if e.get("channels") else None,
                next_step=int(steps[0]["order"]),
                due_at=_parse_dt(due) if due else now,
                status="active",
            )
        )
    await session.flush()
    return seq


def _parse_dt(value: str) -> datetime:
    parsed = datetime.fromisoformat(str(value))
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


async def _holidays(session: AsyncSession) -> tuple[set[date], set[date]]:
    rows = (await session.scalars(select(HolidayOverride))).all()
    return {r.day for r in rows if r.action == "add"}, {r.day for r in rows if r.action == "remove"}


async def _sent_today(session: AsyncSession, sequence: Sequence) -> int:
    start = utcnow() - timedelta(hours=24)
    address = (sequence.sender or {}).get("address")
    stmt = (
        select(func.count())
        .select_from(Message)
        .where(
            Message.org_id == sequence.org_id,
            Message.created_at > start,
            Message.direction == "outbound",
        )
    )
    stmt = (
        stmt.where(Message.from_address == address)
        if address
        else stmt.where(Message.sequence_id == sequence.id)
    )
    return int(await session.scalar(stmt) or 0)


async def send_step(svc: Services, session: AsyncSession, seq: Sequence, enr: Enrollment) -> str:
    step = next((s for s in seq.steps if int(s["order"]) == enr.next_step), None)
    if step is None:
        enr.status = "completed"
        return "completed"
    channel = str(step["channel"])
    to = svc.box.open_json(enr.recipient, "enrollment")
    allowed = enr.channels
    address = to.get("email") if channel == "email" else to.get("phone")
    status = "skipped"
    if address and (not allowed or channel in allowed):
        variables = dict(enr.variables or {})
        headers: dict[str, str] = {}
        if channel == "email":
            unsubscribe = variables.get("list_unsubscribe_url") or variables.get("unsubscribe_url")
            if unsubscribe:
                headers = {
                    "List-Unsubscribe": f"<{unsubscribe}>",
                    "List-Unsubscribe-Post": "List-Unsubscribe=One-Click",
                }
        message = Message(
            id=new_id("msg"),
            org_id=seq.org_id,
            product=seq.product,
            direction="outbound",
            channel=channel,
            kind="sequence",
            ref=seq.ref,
            recipient=svc.box.seal(address, "recipient"),
            contact_hashes={channel: (enr.contact_hashes or {}).get(channel, "")},
            subject=render(step.get("subject") or "", variables) or None,
            body=render(str(step.get("body") or ""), variables),
            headers=headers,
            from_name=(seq.sender or {}).get("display_name"),
            status="queued",
            sequence_id=seq.id,
            enrollment_id=enr.id,
            enrollment_ref=enr.ref,
            step=int(step["order"]),
        )
        session.add(message)
        await session.flush()
        await deliver(svc, session, message, seq.sender)
        status = message.status
    if status in {"suppressed", "bounced"}:
        enr.status = "stopped"
        enr.stopped_reason = status
        return status
    later = [s for s in seq.steps if int(s["order"]) > enr.next_step]
    if not later:
        enr.status = "completed"
    else:
        nxt = later[0]
        enr.next_step = int(nxt["order"])
        enr.due_at = utcnow() + timedelta(days=int(nxt.get("delay_days", 3)))
    return status


async def tick(svc: Services) -> int:
    processed = 0
    async with svc.sessionmaker() as session, session.begin():
        extra, removed = await _holidays(session)
        holidays = sendwindow.holiday_set(utcnow().date(), extra, removed)
        rows = (
            await session.execute(
                select(Enrollment, Sequence)
                .join(Sequence, Sequence.id == Enrollment.sequence_id)
                .where(
                    Enrollment.status == "active",
                    Enrollment.due_at <= utcnow(),
                    Sequence.status == "active",
                )
                .order_by(Enrollment.due_at)
                .limit(BATCH)
                .with_for_update(of=Enrollment, skip_locked=True)
            )
        ).all()
        caps: dict[str, int] = {}
        for enr, seq in rows:
            window = sendwindow.from_payload(
                seq.send_window or {}, svc.settings.time_zone, holidays
            )
            now = utcnow()
            if not window.is_open(now):
                enr.due_at = window.next_open(now)
                continue
            cap = int((seq.sender or {}).get("daily_cap") or DEFAULT_DAILY_CAP)
            if seq.id not in caps:
                caps[seq.id] = await _sent_today(session, seq)
            if caps[seq.id] >= cap:
                enr.due_at = window.next_open(now + timedelta(hours=12))
                continue
            await send_step(svc, session, seq, enr)
            caps[seq.id] += 1
            processed += 1
        for seq in {s.id: s for _, s in rows}.values():
            remaining = await session.scalar(
                select(func.count())
                .select_from(Enrollment)
                .where(Enrollment.sequence_id == seq.id, Enrollment.status == "active")
            )
            if not remaining:
                seq.status = "completed"
    return processed
