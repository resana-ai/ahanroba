import re
from email import message_from_bytes, policy
from email.message import EmailMessage
from html import unescape
from typing import Any

import structlog
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ahanroba_common.events import Topics
from ahanroba_common.ids import new_id
from ahanroba_common.normalize import fold, normalize_phone
from resana_core.container import Services
from resana_core.models import Enrollment, Message, Sequence
from resana_core.outbox import emit
from resana_core.security import utcnow
from resana_core.services.comms import refs, suppress

log = structlog.get_logger()
_LOCAL = re.compile(r"^(reply|bounce)\+(msg_[0-9A-Z]{26})@", re.IGNORECASE)
_FEEDBACK = re.compile(r"^(fbl|abuse)@", re.IGNORECASE)
_REFERENCE = re.compile(r"(?:reply|bounce)\+(msg_[0-9A-Z]{26})@", re.IGNORECASE)
_FEEDBACK_TYPE = re.compile(r"^Feedback-Type:\s*([a-z-]+)", re.MULTILINE | re.IGNORECASE)
# Leading space only within the line; "\s*" would rescan every blank line below each one.
_QUOTE_MARKERS = (
    re.compile(r"^[^\S\n]*On .{4,200}wrote:\s*$", re.MULTILINE),
    re.compile(r"^[^\S\n]*در تاریخ .{2,200}نوشت:?\s*$", re.MULTILINE),
    re.compile(r"^[^\S\n]*-{2,}\s*Original Message\s*-{2,}", re.MULTILINE | re.IGNORECASE),
    re.compile(r"^[^\S\n]*From: .+$", re.MULTILINE),
)
_STATUS = re.compile(r"^Status:\s*([245])\.\d{1,3}\.\d{1,3}", re.MULTILINE | re.IGNORECASE)
SMS_STOP = {"لغو", "لغو11", "لغو۱۱", "stop", "11", "۱۱", "unsubscribe", "انصراف"}


def _text_of(message: EmailMessage) -> str:
    part = message.get_body(preferencelist=("plain", "html"))
    if part is None:
        return ""
    content = str(part.get_content())
    if part.get_content_type() == "text/html":
        content = unescape(re.sub(r"<(br|/p|/div)[^>]*>", "\n", content, flags=re.IGNORECASE))
        content = re.sub(r"<[^>]+>", "", content)
    return content


def strip_quoted(text: str) -> str:
    cut = len(text)
    for marker in _QUOTE_MARKERS:
        found = marker.search(text)
        if found:
            cut = min(cut, found.start())
    lines = [line for line in text[:cut].splitlines() if not line.lstrip().startswith(">")]
    return "\n".join(lines).strip()


def is_auto_reply(message: EmailMessage) -> bool:
    auto = (message.get("Auto-Submitted") or "no").strip().lower()
    precedence = (message.get("Precedence") or "").strip().lower()
    return (
        auto != "no"
        or precedence in {"auto_reply", "junk", "bulk"}
        or bool(message.get("X-Autoreply") or message.get("X-Autorespond"))
    )


def bounce_kind(message: EmailMessage) -> str:
    for part in message.walk():
        if part.get_content_type() in {"message/delivery-status", "text/plain"}:
            payload = part.get_payload(decode=False)
            text = (
                payload
                if isinstance(payload, str)
                else "\n".join(str(p) for p in payload)
                if isinstance(payload, list)
                else ""
            )
            found = _STATUS.search(text)
            if found:
                return "hard" if found.group(1) == "5" else "soft"
    return "hard"


def _part_text(part: Any) -> str:
    payload = part.get_payload(decode=False)
    if isinstance(payload, str):
        return payload
    if isinstance(payload, list):
        return "\n".join(str(p) for p in payload)
    return str(payload or "")


def feedback_report(message: EmailMessage) -> tuple[str, str] | None:
    if message.get_content_type() != "multipart/report":
        return None
    if str(message.get_param("report-type") or "").lower() != "feedback-report":
        return None
    feedback_type = "abuse"
    reference: str | None = None
    for part in message.walk():
        kind = part.get_content_type()
        if kind not in {"message/feedback-report", "message/rfc822", "text/rfc822-headers"}:
            continue
        text = _part_text(part)
        if kind == "message/feedback-report":
            found_type = _FEEDBACK_TYPE.search(text)
            if found_type:
                feedback_type = found_type.group(1).lower()
        found = _REFERENCE.search(text)
        if found and reference is None:
            reference = found.group(1).upper().replace("MSG_", "msg_")
    return (reference, feedback_type) if reference else None


async def _complaint(session: AsyncSession, report: tuple[str, str]) -> str | None:
    message_id, feedback_type = report
    original = await session.get(Message, message_id)
    if original is None or original.direction != "outbound" or original.channel != "email":
        return None
    original.status = "complained"
    original.error = f"complaint:{feedback_type}"[:200]
    contact_hash = (original.contact_hashes or {}).get("email")
    if original.org_id and contact_hash:
        await suppress(session, original.org_id, "email", contact_hash, "complaint")
        emit(
            session,
            "core.contact.unsubscribed",
            {
                "org_id": original.org_id,
                "channel": "email",
                "contact_hash": contact_hash,
                "source": "complaint",
            },
            topic=Topics.CORE_CONTACT,
            org_id=original.org_id,
            subject=contact_hash,
        )
    emit(
        session,
        "core.message.complained",
        {**refs(original), "feedback_type": feedback_type},
        topic=Topics.CORE_MESSAGE,
        org_id=original.org_id,
        subject=original.id,
    )
    return original.id


async def _received(
    session: AsyncSession, original: Message, text: str, channel: str, kind: str
) -> Message:
    inbound = Message(
        id=new_id("msg"),
        org_id=original.org_id,
        product=original.product,
        direction="inbound",
        channel=channel,
        kind=kind,
        ref=original.ref,
        contact_hashes=original.contact_hashes,
        body=text[:20000],
        headers={},
        status="received",
        sequence_id=original.sequence_id,
        enrollment_id=original.enrollment_id,
        enrollment_ref=original.enrollment_ref,
        step=original.step,
        reply_to_message_id=original.id,
        conversation_id=original.conversation_id,
    )
    session.add(inbound)
    if original.enrollment_id:
        enr = await session.get(Enrollment, original.enrollment_id)
        seq = await session.get(Sequence, original.sequence_id) if original.sequence_id else None
        if enr is not None and enr.status == "active" and (seq is None or seq.stop_on_reply):
            enr.status = "replied"
    await session.flush()
    emit(
        session,
        "core.message.received",
        {**refs(inbound), "kind": kind},
        topic=Topics.CORE_MESSAGE,
        org_id=inbound.org_id,
        subject=inbound.id,
    )
    return inbound


async def handle_email(svc: Services, raw: bytes, recipients: list[str]) -> list[str]:
    parsed = message_from_bytes(raw, policy=policy.default)
    if not isinstance(parsed, EmailMessage):
        return []
    handled: list[str] = []
    async with svc.sessionmaker() as session, session.begin():
        if any(_FEEDBACK.match(r.strip("<>")) for r in recipients):
            report = feedback_report(parsed)
            if report is not None:
                complained = await _complaint(session, report)
                if complained:
                    handled.append(complained)
        for rcpt in recipients:
            match = _LOCAL.match(rcpt.strip("<>"))
            if not match:
                continue
            action, message_id = (
                match.group(1).lower(),
                match.group(2).upper().replace("MSG_", "msg_"),
            )
            original = await session.get(Message, message_id)
            if original is None or original.direction != "outbound":
                continue
            if action == "bounce":
                kind = bounce_kind(parsed)
                original.status = "bounced" if kind == "hard" else original.status
                original.error = f"{kind}_bounce"
                if kind == "hard" and original.enrollment_id:
                    enr = await session.get(Enrollment, original.enrollment_id)
                    if enr is not None and enr.status == "active":
                        enr.status = "stopped"
                        enr.stopped_reason = "bounced"
                emit(
                    session,
                    "core.message.failed",
                    {**refs(original), "reason": f"{kind}_bounce", "bounce": kind},
                    topic=Topics.CORE_MESSAGE,
                    org_id=original.org_id,
                    subject=original.id,
                )
            else:
                text = strip_quoted(_text_of(parsed))
                kind = "auto_reply" if is_auto_reply(parsed) else "reply"
                await _received(session, original, text, "email", kind)
            handled.append(message_id)
    log.info("inbound_email", handled=len(handled))
    return handled


async def handle_sms(svc: Services, sender: str, text: str) -> str | None:
    phone_hash = svc.hasher.phone(sender)
    if phone_hash is None:
        return None
    async with svc.sessionmaker() as session, session.begin():
        original = await session.scalar(
            select(Message)
            .where(
                Message.direction == "outbound",
                Message.channel == "sms",
                Message.contact_hashes["sms"].astext == phone_hash,
            )
            .order_by(Message.created_at.desc())
            .limit(1)
        )
        if original is None or original.org_id is None:
            return None
        if fold(text).strip().replace(" ", "") in {fold(w) for w in SMS_STOP}:
            await suppress(session, original.org_id, "sms", phone_hash, "sms_stop")
            emit(
                session,
                "core.contact.unsubscribed",
                {
                    "org_id": original.org_id,
                    "channel": "sms",
                    "contact_hash": phone_hash,
                    "source": "sms_keyword",
                },
                topic=Topics.CORE_CONTACT,
                org_id=original.org_id,
                subject=phone_hash,
            )
        inbound = await _received(session, original, text, "sms", "reply")
        return inbound.id


async def sms_delivery(svc: Services, provider_ref: str, status: int) -> None:
    async with svc.sessionmaker() as session, session.begin():
        message = await session.scalar(
            select(Message).where(Message.provider_ref == provider_ref, Message.channel == "sms")
        )
        if message is None:
            return
        if status in {11, 14, 6, 16}:
            message.status = "failed"
            message.error = f"kavenegar_{status}"
            emit(
                session,
                "core.message.failed",
                {
                    **refs(message),
                    "reason": f"carrier_{status}",
                    "bounce": "hard" if status in {11, 14} else "soft",
                },
                topic=Topics.CORE_MESSAGE,
                org_id=message.org_id,
                subject=message.id,
            )
        elif status == 10:
            message.delivered_at = utcnow()


def normalize_sender(value: str) -> str:
    return normalize_phone(value) or value


class SmtpHandler:
    def __init__(self, svc: Services) -> None:
        self.svc = svc

    async def handle_RCPT(
        self, server: Any, session: Any, envelope: Any, address: str, rcpt_options: Any
    ) -> str:
        domain = self.svc.settings.inbound_domain.lower()
        if not address.lower().endswith(f"@{domain}") or not (
            _LOCAL.match(address) or _FEEDBACK.match(address)
        ):
            return "550 5.1.1 Unknown recipient"
        envelope.rcpt_tos.append(address)
        return "250 OK"

    async def handle_DATA(self, server: Any, session: Any, envelope: Any) -> str:
        content = envelope.original_content or envelope.content
        if isinstance(content, str):
            content = content.encode()
        try:
            await handle_email(self.svc, bytes(content), list(envelope.rcpt_tos))
        except Exception:
            log.exception("inbound_email_failed")
            return "451 4.3.0 Temporary failure, try again"
        return "250 Message accepted"
