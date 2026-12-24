from typing import Annotated
from urllib.parse import parse_qs, urlparse

from fastapi import APIRouter, Form, Request
from fastapi.responses import Response
from sqlalchemy import select

from resana_core.i18n import detect, t
from resana_core.models import OAuthClient, Org, User
from resana_core.services import identity
from resana_core.services.identity import IdentityError
from resana_core.web.common import (
    SESSION_COOKIE,
    CurrentUser,
    Db,
    Svc,
    csrf_ok,
    finish,
    html_error,
    message_page,
    page,
    redirect,
    safe_continue,
)

router = APIRouter(include_in_schema=False)


async def _client_name(session: Db, continue_url: str) -> str | None:
    if "client_id=" not in continue_url:
        return None
    values = parse_qs(urlparse(continue_url).query).get("client_id") or []
    client_id = values[0] if values else None
    if not client_id:
        return None
    client = await session.get(OAuthClient, client_id)
    return client.name if client else None


def _set_session(request: Request, response: Response, raw: str, svc: Svc) -> Response:
    response.set_cookie(
        SESSION_COOKIE,
        raw,
        max_age=svc.settings.session_ttl_s,
        httponly=True,
        samesite="lax",
        secure=svc.settings.secure_cookies,
        path="/",
    )
    return response


@router.get("/")
async def root(request: Request, user: CurrentUser) -> Response:
    return redirect(request, "/account" if user else "/signin")


@router.get("/signin")
async def signin_form(request: Request, session: Db, svc: Svc, user: CurrentUser) -> Response:
    target = safe_continue(request.query_params.get("continue"))
    if user is not None:
        return redirect(request, target)
    return page(
        request,
        "signin",
        None,
        continue_url=target,
        client_name=await _client_name(session, target),
        allow_signup=svc.settings.allow_signup,
    )


@router.post("/signin")
async def signin(
    request: Request,
    session: Db,
    svc: Svc,
    email: Annotated[str, Form()] = "",
    password: Annotated[str, Form()] = "",
    csrf: Annotated[str, Form()] = "",
    continue_: Annotated[str, Form(alias="continue")] = "/account",
) -> Response:
    locale = detect(request)
    target = safe_continue(continue_)
    error_key: str | None = None
    if not csrf_ok(request, csrf):
        error_key = "error.csrf"
    else:
        try:
            user = await identity.authenticate(session, email, password)
        except IdentityError as exc:
            error_key = exc.code
        else:
            raw = await identity.start_session(
                session, user, request.headers.get("user-agent"), svc.settings.session_ttl_s
            )
            return _set_session(request, redirect(request, target, locale), raw, svc)
    return page(
        request,
        "signin",
        None,
        status=401 if error_key in {"signin.invalid"} else 400,
        error=t(locale, error_key),
        email=email,
        continue_url=target,
        client_name=await _client_name(session, target),
        allow_signup=svc.settings.allow_signup,
    )


@router.post("/signout")
async def signout(request: Request, session: Db, csrf: Annotated[str, Form()] = "") -> Response:
    if csrf_ok(request, csrf):
        await identity.end_session(session, request.cookies.get(SESSION_COOKIE))
    response = redirect(request, "/signin")
    response.delete_cookie(SESSION_COOKIE, path="/")
    return response


@router.get("/signup")
async def signup_form(request: Request, session: Db, svc: Svc, user: CurrentUser) -> Response:
    target = safe_continue(request.query_params.get("continue"))
    if user is not None:
        return redirect(request, target)
    invitation = None
    token = request.query_params.get("invite")
    if token:
        invitation = await identity.pending_invitation(session, token)
    return page(
        request,
        "signup",
        None,
        continue_url=target,
        form={},
        invitation=invitation,
        allow_signup=svc.settings.allow_signup,
    )


@router.post("/signup")
async def signup(
    request: Request,
    session: Db,
    svc: Svc,
    name: Annotated[str, Form()] = "",
    name_en: Annotated[str, Form()] = "",
    email: Annotated[str, Form()] = "",
    password: Annotated[str, Form()] = "",
    kind: Annotated[str, Form()] = "hiring",
    org_name: Annotated[str, Form()] = "",
    org_name_en: Annotated[str, Form()] = "",
    terms: Annotated[str, Form()] = "",
    csrf: Annotated[str, Form()] = "",
    continue_: Annotated[str, Form(alias="continue")] = "/account",
) -> Response:
    locale = detect(request)
    target = safe_continue(continue_)
    form = {
        "name": name,
        "name_en": name_en,
        "email": email,
        "kind": kind,
        "org_name": org_name,
        "org_name_en": org_name_en,
    }
    invitation = None
    if target.startswith("/invite/"):
        invitation = await identity.pending_invitation(
            session, target.removeprefix("/invite/").split("?")[0]
        )
    error_key: str | None = None
    if not csrf_ok(request, csrf):
        error_key = "error.csrf"
    elif not svc.settings.allow_signup and invitation is None:
        error_key = "signup.disabled"
    elif not terms:
        error_key = "error.terms"
    elif kind == "hiring" and invitation is None and not org_name.strip():
        error_key = "error.required"
    if error_key is None:
        try:
            user = await identity.create_user(
                session, email=email, password=password, name=name, name_en=name_en, locale=locale
            )
            if kind == "hiring" and invitation is None:
                await identity.create_org(session, user, org_name, org_name_en)
            raw = await identity.start_session(
                session, user, request.headers.get("user-agent"), svc.settings.session_ttl_s
            )
            await identity.send_verification(svc, session, user)
        except IdentityError as exc:
            error_key = exc.code
        else:
            if kind == "candidate" and target == "/account":
                target = "/me/profile"
            return _set_session(request, redirect(request, target, locale), raw, svc)
    return page(
        request,
        "signup",
        None,
        status=400,
        error=t(locale, error_key),
        form=form,
        continue_url=target,
        invitation=invitation,
        allow_signup=svc.settings.allow_signup,
    )


@router.get("/forgot-password")
async def forgot_form(request: Request, user: CurrentUser) -> Response:
    return page(request, "forgot", user)


@router.post("/forgot-password")
async def forgot(
    request: Request,
    session: Db,
    svc: Svc,
    user: CurrentUser,
    email: Annotated[str, Form()] = "",
    csrf: Annotated[str, Form()] = "",
) -> Response:
    if csrf_ok(request, csrf):
        await identity.request_reset(svc, session, email, detect(request))
    return message_page(request, user, "forgot.title", "forgot.sent")


@router.get("/reset-password")
async def reset_form(request: Request, user: CurrentUser) -> Response:
    token = request.query_params.get("token", "")
    return page(request, "reset", user, token=token)


@router.post("/reset-password")
async def reset(
    request: Request,
    session: Db,
    user: CurrentUser,
    token: Annotated[str, Form()] = "",
    password: Annotated[str, Form()] = "",
    password2: Annotated[str, Form()] = "",
    csrf: Annotated[str, Form()] = "",
) -> Response:
    locale = detect(request)
    error_key = None
    if not csrf_ok(request, csrf):
        error_key = "error.csrf"
    elif password != password2:
        error_key = "error.passwordMismatch"
    else:
        try:
            await identity.reset_password(session, token, password)
        except IdentityError as exc:
            error_key = exc.code
    if error_key:
        return page(request, "reset", user, status=400, token=token, error=t(locale, error_key))
    response = message_page(
        request, None, "reset.title", "reset.done", action=("signin.submit", "/signin")
    )
    response.delete_cookie(SESSION_COOKIE, path="/")
    return response


@router.get("/verify-email")
async def verify(request: Request, session: Db, user: CurrentUser) -> Response:
    verified = await identity.verify_email(session, request.query_params.get("token", ""))
    if verified is None:
        return html_error(request, user, "error.linkInvalid", 400)
    return message_page(request, user, "verify.done", action=("continue", "/account"))


@router.post("/verify-email/resend")
async def resend(
    request: Request, session: Db, svc: Svc, user: CurrentUser, csrf: Annotated[str, Form()] = ""
) -> Response:
    if user is None:
        return redirect(request, "/signin")
    if csrf_ok(request, csrf) and user.email_verified_at is None:
        await identity.send_verification(svc, session, user)
    return redirect(request, "/account?notice=verify.sent")


@router.get("/invite/{token}")
async def invite_page(token: str, request: Request, session: Db, user: CurrentUser) -> Response:
    invitation = await identity.pending_invitation(session, token)
    if invitation is None:
        return html_error(request, user, "error.linkInvalid", 404)
    org = await session.get(Org, invitation.org_id)
    inviter = await session.get(User, invitation.invited_by)
    locale = detect(request, user.locale if user else None)
    return page(
        request,
        "invite",
        user,
        token=token,
        invitation=invitation,
        org_name=(
            org.name_en if locale == "en" and org and org.name_en else org.name if org else "—"
        ),
        inviter_name=(
            inviter.name_en
            if locale == "en" and inviter and inviter.name_en
            else inviter.name
            if inviter
            else "—"
        ),
    )


@router.post("/invite/{token}")
async def accept_invite(
    token: str, request: Request, session: Db, user: CurrentUser, csrf: Annotated[str, Form()] = ""
) -> Response:
    if user is None:
        return redirect(request, f"/signin?continue=/invite/{token}")
    invitation = await identity.pending_invitation(session, token)
    if invitation is None or not csrf_ok(request, csrf):
        return html_error(request, user, "error.linkInvalid", 400)
    try:
        await identity.accept_invitation(session, invitation, user)
    except IdentityError:
        return html_error(request, user, "error.forbidden", 403)
    org = await session.scalar(select(Org).where(Org.id == invitation.org_id))
    locale = detect(request, user.locale)
    name = org.name_en if org and locale == "en" and org.name_en else (org.name if org else "")
    return finish(
        request,
        page(
            request,
            "message",
            user,
            heading=t(locale, "invite.accepted", org=name),
            body=None,
            action_label=t(locale, "continue"),
            action_url="/account",
        ),
        locale,
    )
