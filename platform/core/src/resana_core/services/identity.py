from dataclasses import dataclass
from datetime import timedelta
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from ahanroba_common.events import Topics
from ahanroba_common.ids import new_id
from ahanroba_common.normalize import normalize_email, normalize_phone
from resana_core.container import Services
from resana_core.i18n import normalize, t
from resana_core.models import (
    AuditEvent,
    BrowserSession,
    Invitation,
    Membership,
    Org,
    Otp,
    Plan,
    RefreshToken,
    User,
)
from resana_core.outbox import emit
from resana_core.security import (
    hash_password,
    needs_rehash,
    new_token,
    sha256,
    utcnow,
    verify_password,
)
from resana_core.services import system_mail

ROLES = ("owner", "admin", "recruiter", "hiring_manager", "viewer")
ROLE_RANK = {r: i for i, r in enumerate(reversed(ROLES))}
MIN_PASSWORD = 10
MAX_FAILED = 8
FAILED_WINDOW = timedelta(minutes=15)
RESET_TTL = timedelta(hours=1)
VERIFY_TTL = timedelta(hours=48)
INVITE_TTL = timedelta(days=7)


def membership_changed(
    session: AsyncSession, org_id: str, user_id: str, role: str | None, change: str
) -> None:
    emit(
        session,
        "core.org.membership_changed",
        {"org_id": org_id, "user_id": user_id, "role": role, "change": change},
        topic=Topics.CORE_USER,
        org_id=org_id,
        subject=user_id,
    )


class IdentityError(Exception):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True, slots=True)
class OrgRole:
    org: Org
    role: str


def clean_email(raw: str) -> str:
    value = normalize_email(raw or "")
    if not value:
        raise IdentityError("error.emailInvalid")
    return value


async def user_by_email(session: AsyncSession, email: str) -> User | None:
    value = normalize_email(email or "")
    if not value:
        return None
    return await session.scalar(select(User).where(User.email == value, User.status == "active"))


async def create_user(
    session: AsyncSession,
    *,
    email: str,
    password: str,
    name: str,
    name_en: str | None = None,
    locale: str = "en",
    title: str | None = None,
    phone: str | None = None,
) -> User:
    address = clean_email(email)
    if len(password) < MIN_PASSWORD:
        raise IdentityError("error.passwordShort")
    if not name.strip():
        raise IdentityError("error.required")
    if await session.scalar(select(User.id).where(User.email == address)):
        raise IdentityError("error.emailTaken")
    mobile = normalize_phone(phone) if phone else None
    if phone and not mobile:
        raise IdentityError("error.phoneInvalid")
    user = User(
        id=new_id("usr"),
        email=address,
        phone=mobile,
        name=name.strip(),
        name_en=(name_en or "").strip() or None,
        title=(title or "").strip() or None,
        locale=normalize(locale),
        password_hash=hash_password(password),
    )
    session.add(user)
    await session.flush()
    return user


async def failed_attempts(session: AsyncSession, email: str) -> int:
    count = await session.scalar(
        select(func.count())
        .select_from(AuditEvent)
        .where(
            AuditEvent.action == "auth.login_failed",
            AuditEvent.target == sha256(email.casefold()),
            AuditEvent.at > utcnow() - FAILED_WINDOW,
        )
    )
    return int(count or 0)


async def authenticate(session: AsyncSession, email: str, password: str) -> User:
    address = (normalize_email(email or "") or email or "").casefold()
    if await failed_attempts(session, address) >= MAX_FAILED:
        raise IdentityError("signin.throttled")
    user = await user_by_email(session, address)
    if user is None or not verify_password(user.password_hash, password):
        session.add(
            AuditEvent(
                id=new_id("aud"),
                product="core",
                action="auth.login_failed",
                target=sha256(address),
                meta={},
            )
        )
        raise IdentityError("signin.invalid")
    if needs_rehash(user.password_hash):
        user.password_hash = hash_password(password)
    user.last_login_at = utcnow()
    session.add(
        AuditEvent(
            id=new_id("aud"),
            product="core",
            actor_id=user.id,
            action="auth.login",
            target=user.id,
            meta={},
        )
    )
    return user


async def default_plan(session: AsyncSession) -> str:
    plan = await session.scalar(
        select(Plan.id)
        .where(Plan.public.is_(True))
        .order_by(Plan.seat_price_irr.asc().nulls_last())
    )
    if plan is None:
        raise IdentityError("error.generic")
    return plan


async def create_org(
    session: AsyncSession, owner: User, name: str, name_en: str | None, plan_id: str | None = None
) -> Org:
    if not name.strip():
        raise IdentityError("error.required")
    org = Org(
        id=new_id("org"),
        name=name.strip(),
        name_en=(name_en or "").strip() or None,
        plan_id=plan_id or await default_plan(session),
        entitlement_overrides={},
        created_by=owner.id,
    )
    session.add(org)
    await session.flush()
    session.add(Membership(org_id=org.id, user_id=owner.id, role="owner"))
    membership_changed(session, org.id, owner.id, "owner", "added")
    session.add(
        AuditEvent(
            id=new_id("aud"),
            org_id=org.id,
            product="core",
            actor_id=owner.id,
            action="org.created",
            target=org.id,
            meta={},
        )
    )
    emit(
        session,
        "core.entitlement.changed",
        {"org_id": org.id, "plan": org.plan_id},
        topic=Topics.CORE_ENTITLEMENT,
        org_id=org.id,
        subject=org.id,
    )
    await session.flush()
    return org


async def memberships(session: AsyncSession, user_id: str) -> list[OrgRole]:
    rows = (
        await session.execute(
            select(Org, Membership.role)
            .join(Membership, Membership.org_id == Org.id)
            .where(Membership.user_id == user_id, Org.status == "active")
            .order_by(Membership.created_at)
        )
    ).all()
    return [OrgRole(org, role) for org, role in rows]


async def role_in(session: AsyncSession, user_id: str, org_id: str) -> str | None:
    return await session.scalar(
        select(Membership.role).where(Membership.user_id == user_id, Membership.org_id == org_id)
    )


async def start_session(
    session: AsyncSession, user: User, user_agent: str | None, ttl_s: int
) -> str:
    raw = new_token(32)
    session.add(
        BrowserSession(
            id=new_id("ses"),
            token_hash=sha256(raw),
            user_id=user.id,
            expires_at=utcnow() + timedelta(seconds=ttl_s),
            user_agent=(user_agent or "")[:400] or None,
        )
    )
    return raw


async def session_user(session: AsyncSession, raw: str | None) -> User | None:
    if not raw:
        return None
    row = await session.scalar(
        select(BrowserSession).where(
            BrowserSession.token_hash == sha256(raw),
            BrowserSession.revoked_at.is_(None),
            BrowserSession.expires_at > utcnow(),
        )
    )
    if row is None:
        return None
    user = await session.get(User, row.user_id)
    return user if user is not None and user.status == "active" else None


async def end_session(session: AsyncSession, raw: str | None) -> None:
    if raw:
        await session.execute(
            update(BrowserSession)
            .where(BrowserSession.token_hash == sha256(raw))
            .values(revoked_at=utcnow())
        )


async def end_all_sessions(session: AsyncSession, user_id: str) -> None:
    now = utcnow()
    await session.execute(
        update(BrowserSession)
        .where(BrowserSession.user_id == user_id, BrowserSession.revoked_at.is_(None))
        .values(revoked_at=now)
    )
    await session.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=now)
    )


async def _store_token(session: AsyncSession, purpose: str, user: User, ttl: timedelta) -> str:
    raw = new_token(32)
    session.add(
        Otp(
            id=new_id("otp"),
            purpose=purpose,
            channel="email",
            destination_hash=sha256(user.email),
            user_id=user.id,
            code_hash=sha256(raw),
            expires_at=utcnow() + ttl,
        )
    )
    return raw


async def _consume_token(session: AsyncSession, purpose: str, raw: str) -> User | None:
    row = await session.scalar(
        select(Otp)
        .where(
            Otp.purpose == purpose,
            Otp.code_hash == sha256(raw),
            Otp.verified_at.is_(None),
            Otp.expires_at > utcnow(),
        )
        .with_for_update()
    )
    if row is None or row.user_id is None:
        return None
    row.verified_at = utcnow()
    return await session.get(User, row.user_id)


async def send_verification(svc: Services, session: AsyncSession, user: User) -> bool:
    raw = await _store_token(session, "email_verify", user, VERIFY_TTL)
    locale = user.locale
    url = f"{svc.settings.public_url.rstrip('/')}/verify-email?token={raw}&lang={locale}"
    return await system_mail.send(
        svc.mailer,
        svc.settings,
        to=user.email,
        locale=locale,
        subject=t(locale, "mail.verify.subject"),
        title=t(locale, "mail.verify.subject"),
        paragraphs=[t(locale, "mail.verify.body")],
        action=(t(locale, "continue"), url),
    )


async def verify_email(session: AsyncSession, raw: str) -> User | None:
    user = await _consume_token(session, "email_verify", raw)
    if user is not None and user.email_verified_at is None:
        user.email_verified_at = utcnow()
    return user


async def request_reset(svc: Services, session: AsyncSession, email: str, locale: str) -> None:
    user = await user_by_email(session, email)
    if user is None:
        return
    raw = await _store_token(session, "password_reset", user, RESET_TTL)
    url = f"{svc.settings.public_url.rstrip('/')}/reset-password?token={raw}&lang={locale}"
    await system_mail.send(
        svc.mailer,
        svc.settings,
        to=user.email,
        locale=locale,
        subject=t(locale, "mail.reset.subject"),
        title=t(locale, "mail.reset.subject"),
        paragraphs=[t(locale, "mail.reset.body")],
        action=(t(locale, "reset.title"), url),
    )


async def reset_password(session: AsyncSession, raw: str, password: str) -> User:
    if len(password) < MIN_PASSWORD:
        raise IdentityError("error.passwordShort")
    user = await _consume_token(session, "password_reset", raw)
    if user is None:
        raise IdentityError("error.linkInvalid")
    user.password_hash = hash_password(password)
    if user.email_verified_at is None:
        user.email_verified_at = utcnow()
    await end_all_sessions(session, user.id)
    session.add(
        AuditEvent(
            id=new_id("aud"),
            product="core",
            actor_id=user.id,
            action="auth.password_reset",
            target=user.id,
            meta={},
        )
    )
    return user


async def change_password(session: AsyncSession, user: User, current: str, new: str) -> None:
    if not verify_password(user.password_hash, current):
        raise IdentityError("signin.invalid")
    if len(new) < MIN_PASSWORD:
        raise IdentityError("error.passwordShort")
    user.password_hash = hash_password(new)
    session.add(
        AuditEvent(
            id=new_id("aud"),
            product="core",
            actor_id=user.id,
            action="auth.password_changed",
            target=user.id,
            meta={},
        )
    )


async def invite(
    svc: Services, session: AsyncSession, org: Org, inviter: User, email: str, role: str
) -> Invitation:
    if role not in ROLES or role == "owner":
        raise IdentityError("error.required")
    address = clean_email(email)
    existing = await session.scalar(
        select(Membership)
        .join(User, User.id == Membership.user_id)
        .where(Membership.org_id == org.id, User.email == address)
    )
    if existing is not None:
        raise IdentityError("error.emailTaken")
    raw = new_token(32)
    invitation = Invitation(
        id=new_id("inv"),
        org_id=org.id,
        email=address,
        role=role,
        token_hash=sha256(raw),
        invited_by=inviter.id,
        expires_at=utcnow() + INVITE_TTL,
    )
    session.add(invitation)
    session.add(
        AuditEvent(
            id=new_id("aud"),
            org_id=org.id,
            product="core",
            actor_id=inviter.id,
            action="org.member_invited",
            target=address,
            meta={"role": role},
        )
    )
    invitee = await user_by_email(session, address)
    locale = invitee.locale if invitee else inviter.locale
    org_name = org.name_en if locale == "en" and org.name_en else org.name
    inviter_name = inviter.name_en if locale == "en" and inviter.name_en else inviter.name
    role_label = t(locale, f"role.{role}")
    url = f"{svc.settings.public_url.rstrip('/')}/invite/{raw}?lang={locale}"
    await system_mail.send(
        svc.mailer,
        svc.settings,
        to=address,
        locale=locale,
        subject=t(locale, "mail.invite.subject", org=org_name),
        title=t(locale, "mail.invite.subject", org=org_name),
        paragraphs=[
            t(locale, "mail.invite.body", inviter=inviter_name, org=org_name, role=role_label)
        ],
        action=(t(locale, "invite.accept"), url),
    )
    return invitation


async def pending_invitation(session: AsyncSession, raw: str) -> Invitation | None:
    return await session.scalar(
        select(Invitation).where(
            Invitation.token_hash == sha256(raw),
            Invitation.accepted_at.is_(None),
            Invitation.revoked_at.is_(None),
            Invitation.expires_at > utcnow(),
        )
    )


async def accept_invitation(session: AsyncSession, invitation: Invitation, user: User) -> None:
    if invitation.email != user.email:
        raise IdentityError("invite.wrongUser")
    if await role_in(session, user.id, invitation.org_id) is None:
        session.add(Membership(org_id=invitation.org_id, user_id=user.id, role=invitation.role))
        membership_changed(session, invitation.org_id, user.id, invitation.role, "added")
    invitation.accepted_at = utcnow()
    invitation.accepted_by = user.id
    if user.email_verified_at is None:
        user.email_verified_at = utcnow()
    session.add(
        AuditEvent(
            id=new_id("aud"),
            org_id=invitation.org_id,
            product="core",
            actor_id=user.id,
            action="org.member_joined",
            target=user.id,
            meta={"role": invitation.role},
        )
    )


async def set_role(session: AsyncSession, org_id: str, user_id: str, role: str) -> None:
    if role not in ROLES:
        raise IdentityError("error.required")
    member = await session.get(Membership, (org_id, user_id))
    if member is None:
        raise IdentityError("error.notFound")
    if member.role == "owner" and role != "owner" and await _owners(session, org_id) <= 1:
        raise IdentityError("org.lastOwner")
    member.role = role
    membership_changed(session, org_id, user_id, role, "role_changed")


async def remove_member(session: AsyncSession, org_id: str, user_id: str) -> None:
    member = await session.get(Membership, (org_id, user_id))
    if member is None:
        return
    if member.role == "owner" and await _owners(session, org_id) <= 1:
        raise IdentityError("org.lastOwner")
    await session.delete(member)
    membership_changed(session, org_id, user_id, None, "removed")


async def _owners(session: AsyncSession, org_id: str) -> int:
    return int(
        await session.scalar(
            select(func.count())
            .select_from(Membership)
            .where(Membership.org_id == org_id, Membership.role == "owner")
        )
        or 0
    )


def userinfo(user: User, orgs: list[OrgRole]) -> dict[str, Any]:
    return {
        "sub": user.id,
        "name": user.name,
        "name_en": user.name_en or user.name,
        "email": user.email,
        "email_verified": user.email_verified_at is not None,
        "title": user.title or "",
        "locale": user.locale,
        "orgs": [
            {
                "id": o.org.id,
                "name": o.org.name,
                "name_en": o.org.name_en or o.org.name,
                "role": o.role,
            }
            for o in orgs
        ],
        "ops": user.is_ops,
    }


async def delete_user(session: AsyncSession, user: User) -> None:
    for membership in (
        await session.scalars(select(Membership).where(Membership.user_id == user.id))
    ).all():
        if membership.role == "owner" and await _owners(session, membership.org_id) <= 1:
            raise IdentityError("org.lastOwner")
    await end_all_sessions(session, user.id)
    user.status = "deleted"
    user.email = f"deleted+{user.id}@invalid"
    user.phone = None
    user.name = "—"
    user.name_en = None
    user.password_hash = hash_password(new_token(24))
    emit(
        session,
        "core.user.deleted",
        {"user_id": user.id},
        topic=Topics.CORE_USER,
        org_id=None,
        subject=user.id,
    )
