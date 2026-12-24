from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ahanroba_common.ids import new_id
from ahanroba_common.normalize import normalize_email, normalize_phone
from resana_core.container import Services
from resana_core.i18n import t
from resana_core.models import Otp
from resana_core.security import constant_equals, new_code, sha256, utcnow
from resana_core.services import system_mail
from resana_core.services.sms import SmsRejected, SmsUnavailable

OTP_TTL = timedelta(minutes=10)
MAX_ATTEMPTS = 5
MAX_PER_HOUR = 5


class OtpError(Exception):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def destination_of(raw: str) -> tuple[str, str]:
    email = normalize_email(raw) if "@" in raw else None
    if email:
        return "email", email
    phone = normalize_phone(raw)
    if phone:
        return "sms", phone
    raise OtpError("invalid-destination")


async def issue(
    svc: Services,
    session: AsyncSession,
    *,
    destination: str,
    channel: str | None,
    purpose: str,
    bound_hash: str | None,
    locale: str,
    user_id: str | None = None,
) -> Otp:
    kind, value = destination_of(destination)
    channel = channel or kind
    if channel != kind:
        raise OtpError("invalid-destination")
    recent = (
        await session.scalars(
            select(Otp.id).where(
                Otp.destination_hash == sha256(value),
                Otp.created_at > utcnow() - timedelta(hours=1),
            )
        )
    ).all()
    if len(recent) >= MAX_PER_HOUR:
        raise OtpError("rate-limited")
    code = new_code()
    row = Otp(
        id=new_id("otp"),
        purpose=purpose,
        channel=channel,
        destination_hash=sha256(value),
        bound_hash=bound_hash,
        user_id=user_id,
        code_hash=sha256(f"{purpose}:{code}"),
        expires_at=utcnow() + OTP_TTL,
    )
    session.add(row)
    if channel == "email":
        sent = await system_mail.send(
            svc.mailer,
            svc.settings,
            to=value,
            locale=locale,
            subject=t(locale, "mail.otp.subject", code=code),
            title=t(locale, "mail.otp.subject", code=code),
            paragraphs=[t(locale, "mail.otp.body", code=code)],
        )
        if not sent:
            raise OtpError("delivery-failed")
    else:
        try:
            await svc.sms.send(value, t(locale, "sms.otp", code=code))
        except (SmsUnavailable, SmsRejected) as exc:
            raise OtpError("delivery-failed") from exc
    await session.flush()
    return row


async def verify(session: AsyncSession, otp_id: str, code: str) -> tuple[bool, Otp | None]:
    row = await session.scalar(select(Otp).where(Otp.id == otp_id).with_for_update())
    if row is None or row.expires_at < utcnow():
        return False, row
    if row.attempts >= MAX_ATTEMPTS:
        return False, row
    row.attempts += 1
    digits = code.strip().translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789"))
    ok = constant_equals(sha256(f"{row.purpose}:{digits}"), row.code_hash)
    if ok and row.verified_at is None:
        row.verified_at = utcnow()
    return ok, row


def masked(channel: str, value: str) -> str:
    if channel == "email":
        name, _, domain = value.partition("@")
        return f"{name[:1]}•••@{domain}"
    return f"{value[:4]}•••{value[-2:]}"
