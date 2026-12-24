from typing import Annotated

from fastapi import APIRouter, Form, Request
from fastapi.responses import Response
from sqlalchemy import select

from ahanroba_common.ids import new_id
from ahanroba_common.jalali import format_jalali
from ahanroba_common.normalize import normalize_email, normalize_phone
from resana_core.i18n import detect, normalize, t
from resana_core.models import (
    AuditEvent,
    Connection,
    Conversation,
    Invitation,
    Membership,
    Message,
    NetworkProfile,
    Org,
    Plan,
    User,
)
from resana_core.security import utcnow, verify_password
from resana_core.services import billing, identity, network, otp, privacy
from resana_core.services.identity import ROLES, IdentityError
from resana_core.services.mailer import MailUnavailable, SmtpTarget
from resana_core.web.common import (
    SESSION_COOKIE,
    CurrentUser,
    Db,
    Svc,
    csrf_ok,
    html_error,
    message_page,
    page,
    redirect,
)

router = APIRouter(include_in_schema=False)
USAGE_KEYS = (
    ("ahanroba:network_views_per_month", "ahanroba.network_view", "usage.networkViews"),
    ("ahanroba:missions_per_month", "ahanroba.mission", "usage.missions"),
    ("ahanroba:campaign_emails_per_month", "ahanroba.campaign_email", "usage.campaignEmails"),
)


def _split(value: str) -> list[str]:
    return [p.strip() for p in value.replace("،", ",").replace("\n", ",").split(",") if p.strip()]


@router.get("/account")
async def account(request: Request, session: Db, svc: Svc, user: CurrentUser) -> Response:
    if user is None:
        return redirect(request, "/signin?continue=/account")
    orgs = await identity.memberships(session, user.id)
    mailboxes = (
        await session.scalars(
            select(Connection)
            .where(Connection.owner_id == user.id, Connection.kind == "mailbox")
            .order_by(Connection.created_at)
        )
    ).all()
    names = {item.org.id: item.org for item in orgs}
    return page(
        request,
        "account",
        user,
        active="account",
        orgs=orgs,
        mailbox_orgs=[item for item in orgs if item.role in MAILBOX_ROLES],
        mailboxes=[{"connection": c, "org": names.get(c.org_id)} for c in mailboxes],
        product_url=svc.settings.product_url,
    )


@router.post("/account")
async def update_account(
    request: Request,
    session: Db,
    user: CurrentUser,
    name: Annotated[str, Form()] = "",
    name_en: Annotated[str, Form()] = "",
    title: Annotated[str, Form()] = "",
    phone: Annotated[str, Form()] = "",
    locale: Annotated[str, Form()] = "en",
    csrf: Annotated[str, Form()] = "",
) -> Response:
    if user is None:
        return redirect(request, "/signin")
    if not csrf_ok(request, csrf) or not name.strip():
        return redirect(request, "/account")
    mobile = normalize_phone(phone) if phone.strip() else None
    if phone.strip() and not mobile:
        return html_error(request, user, "error.phoneInvalid", 400)
    if mobile and await session.scalar(
        select(User.id).where(User.phone == mobile, User.id != user.id)
    ):
        return html_error(request, user, "error.phoneInvalid", 400)
    user.name = name.strip()
    user.name_en = name_en.strip() or None
    user.title = title.strip() or None
    user.phone = mobile
    user.locale = normalize(locale)
    return redirect(request, f"/account?notice=account.saved&lang={user.locale}")


@router.post("/account/password")
async def change_password(
    request: Request,
    session: Db,
    user: CurrentUser,
    current: Annotated[str, Form()] = "",
    password: Annotated[str, Form()] = "",
    csrf: Annotated[str, Form()] = "",
) -> Response:
    if user is None:
        return redirect(request, "/signin")
    if not csrf_ok(request, csrf):
        return redirect(request, "/account")
    try:
        await identity.change_password(session, user, current, password)
    except IdentityError as exc:
        return html_error(request, user, exc.code, 400)
    return redirect(request, "/account?notice=account.saved")


@router.post("/account/sessions/revoke")
async def revoke_sessions(
    request: Request, session: Db, user: CurrentUser, csrf: Annotated[str, Form()] = ""
) -> Response:
    if user is not None and csrf_ok(request, csrf):
        await identity.end_all_sessions(session, user.id)
    response = redirect(request, "/signin")
    response.delete_cookie(SESSION_COOKIE, path="/")
    return response


@router.post("/account/delete")
async def delete_account(
    request: Request,
    session: Db,
    user: CurrentUser,
    password: Annotated[str, Form()] = "",
    csrf: Annotated[str, Form()] = "",
) -> Response:
    if user is None:
        return redirect(request, "/signin")
    if not csrf_ok(request, csrf) or not verify_password(user.password_hash, password):
        return html_error(request, user, "signin.invalid", 400)
    profile = await session.scalar(select(NetworkProfile).where(NetworkProfile.user_id == user.id))
    try:
        if profile is not None:
            await network.delete_profile(session, profile)
        for membership in (
            await session.scalars(select(Membership).where(Membership.user_id == user.id))
        ).all():
            await identity.remove_member(session, membership.org_id, user.id)
        await identity.delete_user(session, user)
    except IdentityError as exc:
        return html_error(request, user, exc.code, 400)
    response = message_page(request, None, "account.delete", "account.deleteHint")
    response.delete_cookie(SESSION_COOKIE, path="/")
    return response


@router.post("/orgs")
async def create_org(
    request: Request,
    session: Db,
    user: CurrentUser,
    name: Annotated[str, Form()] = "",
    name_en: Annotated[str, Form()] = "",
    csrf: Annotated[str, Form()] = "",
) -> Response:
    if user is None:
        return redirect(request, "/signin")
    if not csrf_ok(request, csrf):
        return redirect(request, "/account")
    try:
        org = await identity.create_org(session, user, name, name_en)
    except IdentityError as exc:
        return html_error(request, user, exc.code, 400)
    return redirect(request, f"/orgs/{org.id}")


async def _manageable(session: Db, user: User | None, org_id: str) -> tuple[Org, str] | None:
    if user is None:
        return None
    role = await identity.role_in(session, user.id, org_id)
    org = await session.get(Org, org_id)
    if org is None or role not in {"owner", "admin"}:
        return None
    return org, role


@router.get("/orgs/{org_id}")
async def org_page(org_id: str, request: Request, session: Db, user: CurrentUser) -> Response:
    if user is None:
        return redirect(request, f"/signin?continue=/orgs/{org_id}")
    found = await _manageable(session, user, org_id)
    if found is None:
        return html_error(request, user, "error.forbidden", 403)
    org, role = found
    locale = detect(request, user.locale)
    members = (
        await session.execute(
            select(User, Membership.role)
            .join(Membership, Membership.user_id == User.id)
            .where(Membership.org_id == org.id)
            .order_by(Membership.created_at)
        )
    ).all()
    invitations = (
        await session.scalars(
            select(Invitation)
            .where(
                Invitation.org_id == org.id,
                Invitation.accepted_at.is_(None),
                Invitation.revoked_at.is_(None),
                Invitation.expires_at > utcnow(),
            )
            .order_by(Invitation.created_at.desc())
        )
    ).all()
    connections = (
        await session.scalars(
            select(Connection).where(Connection.org_id == org.id).order_by(Connection.created_at)
        )
    ).all()
    plan = await session.get(Plan, org.plan_id)
    ent = await billing.entitlements(session, org)
    used = await billing.usage(session, org.id)
    usage = []
    for key, unit, label in USAGE_KEYS:
        limit = ent["entitlements"].get(key)
        if isinstance(limit, int) and limit > 0:
            value = used.get(unit, 0)
            usage.append(
                {
                    "label": t(locale, label),
                    "used": value,
                    "limit": limit,
                    "pct": min(100, round(100 * value / limit)),
                }
            )
    member_rows = [
        {
            "id": u.id,
            "name": u.name,
            "name_en": u.name_en,
            "email": u.email,
            "title": u.title,
            "role": r,
        }
        for u, r in members
    ]
    return page(
        request,
        "org",
        user,
        org=org,
        org_name=org.name_en if locale == "en" and org.name_en else org.name,
        my_role=role,
        can_manage=True,
        roles=ROLES,
        members=member_rows,
        invitations=invitations,
        connections=connections,
        plan=plan,
        seats=ent["seats"],
        usage=usage,
    )


@router.post("/orgs/{org_id}/members/{member_id}")
async def set_role(
    org_id: str,
    member_id: str,
    request: Request,
    session: Db,
    user: CurrentUser,
    role: Annotated[str, Form()] = "",
    csrf: Annotated[str, Form()] = "",
) -> Response:
    found = await _manageable(session, user, org_id)
    if found is None or user is None or not csrf_ok(request, csrf):
        return html_error(request, user, "error.forbidden", 403)
    if role == "owner" and found[1] != "owner":
        return html_error(request, user, "error.forbidden", 403)
    try:
        await identity.set_role(session, org_id, member_id, role)
    except IdentityError as exc:
        return html_error(request, user, exc.code, 400)
    session.add(
        AuditEvent(
            id=new_id("aud"),
            org_id=org_id,
            product="core",
            actor_id=user.id,
            action="org.role_changed",
            target=member_id,
            meta={"role": role},
        )
    )
    return redirect(request, f"/orgs/{org_id}?notice=account.saved")


@router.post("/orgs/{org_id}/members/{member_id}/remove")
async def remove_member(
    org_id: str,
    member_id: str,
    request: Request,
    session: Db,
    user: CurrentUser,
    csrf: Annotated[str, Form()] = "",
) -> Response:
    found = await _manageable(session, user, org_id)
    if found is None or user is None or not csrf_ok(request, csrf):
        return html_error(request, user, "error.forbidden", 403)
    try:
        await identity.remove_member(session, org_id, member_id)
    except IdentityError as exc:
        return html_error(request, user, exc.code, 400)
    session.add(
        AuditEvent(
            id=new_id("aud"),
            org_id=org_id,
            product="core",
            actor_id=user.id,
            action="org.member_removed",
            target=member_id,
            meta={},
        )
    )
    return redirect(request, f"/orgs/{org_id}")


@router.post("/orgs/{org_id}/invitations")
async def invite(
    org_id: str,
    request: Request,
    session: Db,
    svc: Svc,
    user: CurrentUser,
    email: Annotated[str, Form()] = "",
    role: Annotated[str, Form()] = "recruiter",
    csrf: Annotated[str, Form()] = "",
) -> Response:
    found = await _manageable(session, user, org_id)
    if found is None or user is None or not csrf_ok(request, csrf):
        return html_error(request, user, "error.forbidden", 403)
    try:
        await identity.invite(svc, session, found[0], user, email, role)
    except IdentityError as exc:
        return html_error(request, user, exc.code, 400)
    return redirect(request, f"/orgs/{org_id}")


@router.post("/orgs/{org_id}/invitations/{invitation_id}/revoke")
async def revoke_invitation(
    org_id: str,
    invitation_id: str,
    request: Request,
    session: Db,
    user: CurrentUser,
    csrf: Annotated[str, Form()] = "",
) -> Response:
    found = await _manageable(session, user, org_id)
    if found is None or not csrf_ok(request, csrf):
        return html_error(request, user, "error.forbidden", 403)
    invitation = await session.get(Invitation, invitation_id)
    if invitation is not None and invitation.org_id == org_id:
        invitation.revoked_at = utcnow()
    return redirect(request, f"/orgs/{org_id}")


MAILBOX_ROLES = frozenset({"owner", "admin", "recruiter"})


def _back(org_id: str, back: str) -> str:
    return "/account" if back == "account" else f"/orgs/{org_id}"


async def _create_connection(
    request: Request,
    session: Db,
    svc: Svc,
    user: User,
    org_id: str,
    form: dict[str, str],
    back: str,
) -> Response:
    email = normalize_email(form["address"])
    if not email or not form["host"].strip():
        return html_error(request, user, "error.emailInvalid", 400)
    security = form["security"]
    target = SmtpTarget(
        form["host"].strip(),
        int(form["port"] or 587),
        form["username"].strip() or None,
        form["password"] or None,
        security if security in {"starttls", "tls", "none"} else "starttls",
    )
    status, error = "connected", None
    try:
        await svc.mailer.check(target)
    except MailUnavailable as exc:
        status, error = "error", str(exc)[:300]
    cid = new_id("con")
    session.add(
        Connection(
            id=cid,
            org_id=org_id,
            kind="mailbox",
            provider="smtp",
            address=email,
            display_name=form["display_name"].strip() or None,
            owner_id=user.id,
            host=target.host,
            port=target.port,
            username=target.username or "",
            secret=svc.box.seal(form["password"], f"connection:{cid}") if form["password"] else "",
            security=target.security,
            status=status,
            error=error,
            last_checked_at=utcnow(),
        )
    )
    session.add(
        AuditEvent(
            id=new_id("aud"),
            org_id=org_id,
            product="core",
            actor_id=user.id,
            action="org.mailbox_connected",
            target=email,
            meta={"status": status},
        )
    )
    if status != "connected":
        locale = detect(request, user.locale)
        return page(
            request,
            "message",
            user,
            status=400,
            heading=t(locale, "org.connections"),
            body=t(locale, "org.connectionFailed", error=error or ""),
            action_label=t(locale, "back"),
            action_url=_back(org_id, back),
        )
    return redirect(request, f"{_back(org_id, back)}?notice=org.connected")


@router.post("/orgs/{org_id}/connections")
async def add_connection(
    org_id: str,
    request: Request,
    session: Db,
    svc: Svc,
    user: CurrentUser,
    address: Annotated[str, Form()] = "",
    display_name: Annotated[str, Form()] = "",
    host: Annotated[str, Form()] = "",
    port: Annotated[int, Form()] = 587,
    security: Annotated[str, Form()] = "starttls",
    username: Annotated[str, Form()] = "",
    password: Annotated[str, Form()] = "",
    back: Annotated[str, Form()] = "org",
    csrf: Annotated[str, Form()] = "",
) -> Response:
    role = await identity.role_in(session, user.id, org_id) if user else None
    if user is None or role not in MAILBOX_ROLES or not csrf_ok(request, csrf):
        return html_error(request, user, "error.forbidden", 403)
    form = {
        "address": address,
        "display_name": display_name,
        "host": host,
        "port": str(port),
        "security": security,
        "username": username,
        "password": password,
    }
    target = "account" if back == "account" or role not in {"owner", "admin"} else "org"
    return await _create_connection(request, session, svc, user, org_id, form, target)


@router.post("/account/connections")
async def add_my_connection(
    request: Request,
    session: Db,
    svc: Svc,
    user: CurrentUser,
    org_id: Annotated[str, Form()] = "",
    address: Annotated[str, Form()] = "",
    display_name: Annotated[str, Form()] = "",
    host: Annotated[str, Form()] = "",
    port: Annotated[int, Form()] = 587,
    security: Annotated[str, Form()] = "starttls",
    username: Annotated[str, Form()] = "",
    password: Annotated[str, Form()] = "",
    csrf: Annotated[str, Form()] = "",
) -> Response:
    role = await identity.role_in(session, user.id, org_id) if user else None
    if user is None or role not in MAILBOX_ROLES or not csrf_ok(request, csrf):
        return html_error(request, user, "error.forbidden", 403)
    form = {
        "address": address,
        "display_name": display_name,
        "host": host,
        "port": str(port),
        "security": security,
        "username": username,
        "password": password,
    }
    return await _create_connection(request, session, svc, user, org_id, form, "account")


@router.post("/orgs/{org_id}/connections/{connection_id}/remove")
async def remove_connection(
    org_id: str,
    connection_id: str,
    request: Request,
    session: Db,
    user: CurrentUser,
    back: Annotated[str, Form()] = "org",
    csrf: Annotated[str, Form()] = "",
) -> Response:
    if user is None or not csrf_ok(request, csrf):
        return html_error(request, user, "error.forbidden", 403)
    role = await identity.role_in(session, user.id, org_id)
    connection = await session.get(Connection, connection_id)
    if connection is None or connection.org_id != org_id:
        return redirect(request, _back(org_id, back))
    if role not in {"owner", "admin"} and connection.owner_id != user.id:
        return html_error(request, user, "error.forbidden", 403)
    await session.delete(connection)
    return redirect(request, _back(org_id, back))


@router.get("/me/profile")
async def profile_page(request: Request, session: Db, user: CurrentUser) -> Response:
    if user is None:
        return redirect(request, "/signin?continue=/me/profile")
    profile = await session.scalar(select(NetworkProfile).where(NetworkProfile.user_id == user.id))
    return page(
        request,
        "profile",
        user,
        active="profile",
        profile=profile,
        visible_options=network.VISIBLE_OPTIONS,
        field_labels=network.FIELD_LABELS,
    )


@router.post("/me/profile")
async def save_profile(
    request: Request,
    session: Db,
    svc: Svc,
    user: CurrentUser,
    headline: Annotated[str, Form()] = "",
    city: Annotated[str, Form()] = "",
    experience_years: Annotated[str, Form()] = "",
    skills: Annotated[str, Form()] = "",
    industries: Annotated[str, Form()] = "",
    summary: Annotated[str, Form()] = "",
    remote_ok: Annotated[str, Form()] = "",
    discoverable: Annotated[str, Form()] = "",
    visible_fields: Annotated[list[str] | None, Form()] = None,
    csrf: Annotated[str, Form()] = "",
) -> Response:
    if user is None:
        return redirect(request, "/signin")
    if not csrf_ok(request, csrf) or not headline.strip():
        return html_error(request, user, "error.required", 400)
    digits = experience_years.strip().translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹", "0123456789"))
    years = int(digits) if digits.isdigit() else None
    await network.upsert_profile(
        session,
        svc.embedder,
        user,
        network.ProfileInput(
            headline=headline,
            city=city or None,
            remote_ok=bool(remote_ok),
            experience_years=years if years is None or 0 <= years <= 60 else None,
            skills=_split(skills),
            industries=_split(industries),
            summary=summary or None,
            visible_fields=list(visible_fields or []),
            discoverable=bool(discoverable),
        ),
    )
    return redirect(request, "/me/profile?notice=profile.saved")


@router.post("/me/profile/delete")
async def delete_profile(
    request: Request, session: Db, user: CurrentUser, csrf: Annotated[str, Form()] = ""
) -> Response:
    if user is None:
        return redirect(request, "/signin")
    profile = await session.scalar(select(NetworkProfile).where(NetworkProfile.user_id == user.id))
    if profile is not None and csrf_ok(request, csrf):
        await network.delete_profile(session, profile)
    return redirect(request, "/me/profile")


@router.get("/me/requests")
async def requests_page(request: Request, session: Db, user: CurrentUser) -> Response:
    if user is None:
        return redirect(request, "/signin?continue=/me/requests")
    locale = detect(request, user.locale)
    rows = (
        await session.execute(
            select(Conversation, Message, Org)
            .join(NetworkProfile, NetworkProfile.id == Conversation.profile_id)
            .join(Message, Message.id == Conversation.message_id)
            .join(Org, Org.id == Conversation.org_id)
            .where(NetworkProfile.user_id == user.id)
            .order_by(Conversation.created_at.desc())
        )
    ).all()
    items = [
        {
            "id": c.id,
            "status": c.status,
            "body": m.body,
            "org_name": o.name_en if locale == "en" and o.name_en else o.name,
            "created": format_jalali(c.created_at.date())
            if locale == "fa"
            else c.created_at.date().isoformat(),
        }
        for c, m, o in rows
    ]
    return page(request, "requests", user, active="requests", items=items)


@router.post("/me/requests/{conversation_id}/{decision}")
async def decide_request(
    conversation_id: str,
    decision: str,
    request: Request,
    session: Db,
    user: CurrentUser,
    csrf: Annotated[str, Form()] = "",
) -> Response:
    if user is None:
        return redirect(request, "/signin")
    if decision not in {"accept", "decline", "revoke"} or not csrf_ok(request, csrf):
        return html_error(request, user, "error.forbidden", 403)
    try:
        await network.decide(session, user, conversation_id, decision)
    except network.NetworkError:
        return html_error(request, user, "error.linkInvalid", 400)
    return redirect(request, f"/me/requests#{conversation_id}")


@router.get("/privacy")
async def privacy_page(request: Request, user: CurrentUser) -> Response:
    return page(request, "privacy", user, active="privacy", step="contact")


@router.post("/privacy")
async def privacy_start(
    request: Request,
    session: Db,
    svc: Svc,
    user: CurrentUser,
    contact: Annotated[str, Form()] = "",
    csrf: Annotated[str, Form()] = "",
) -> Response:
    locale = detect(request, user.locale if user else None)
    if not csrf_ok(request, csrf):
        return page(
            request, "privacy", user, status=400, step="contact", error=t(locale, "error.csrf")
        )
    try:
        row = await otp.issue(
            svc,
            session,
            destination=contact.strip(),
            channel=None,
            purpose="core_dsr",
            bound_hash=None,
            locale=locale,
            user_id=user.id if user else None,
        )
        channel, value = otp.destination_of(contact.strip())
    except otp.OtpError as exc:
        key = "error.emailInvalid" if exc.code == "invalid-destination" else "error.generic"
        return page(request, "privacy", user, status=400, step="contact", error=t(locale, key))
    row.bound_hash = svc.box.seal_json({"channel": channel, "value": value}, "privacy")
    return page(
        request,
        "privacy",
        user,
        active="privacy",
        step="verify",
        otp_id=row.id,
        destination=otp.masked(channel, value),
    )


@router.post("/privacy/verify")
async def privacy_verify(
    request: Request,
    session: Db,
    svc: Svc,
    user: CurrentUser,
    otp_id: Annotated[str, Form()] = "",
    code: Annotated[str, Form()] = "",
    kind: Annotated[str, Form()] = "export",
    csrf: Annotated[str, Form()] = "",
) -> Response:
    locale = detect(request, user.locale if user else None)
    ok, row = await otp.verify(session, otp_id, code)
    if (
        not csrf_ok(request, csrf)
        or not ok
        or row is None
        or row.purpose != "core_dsr"
        or not row.bound_hash
    ):
        return page(
            request,
            "privacy",
            user,
            status=400,
            step="contact",
            error=t(locale, "error.codeInvalid"),
        )
    contact = svc.box.open_json(row.bound_hash, "privacy")
    channel, value = str(contact["channel"]), str(contact["value"])
    request_row = await privacy.open_request(
        svc,
        session,
        kind="delete" if kind == "delete" else "export",
        channel=channel,
        value=value,
        user=user,
        locale=locale,
    )
    row.bound_hash = None
    due = (
        format_jalali(request_row.due_at.date())
        if locale == "fa"
        else request_row.due_at.date().isoformat()
    )
    return page(
        request,
        "privacy",
        user,
        active="privacy",
        step="done",
        destination=otp.masked(channel, value),
        dsr=request_row,
        due=due,
    )
