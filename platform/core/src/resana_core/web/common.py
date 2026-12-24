from collections.abc import AsyncIterator
from typing import Annotated, Any
from urllib.parse import urlencode

from fastapi import Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from fastapi.templating import Jinja2Templates
from sqlalchemy.ext.asyncio import AsyncSession

from resana_core.container import Services
from resana_core.i18n import LANG_COOKIE, LOCALES, STRINGS, detect, t
from resana_core.models import User
from resana_core.security import constant_equals, new_token
from resana_core.services.identity import session_user
from resana_core.settings import PACKAGE_DIR

SESSION_COOKIE = "resana_session"
CSRF_COOKIE = "resana_csrf"
templates = Jinja2Templates(directory=str(PACKAGE_DIR / "templates"))


def services(request: Request) -> Services:
    svc: Services = request.app.state.services
    return svc


async def db(request: Request) -> AsyncIterator[AsyncSession]:
    async with services(request).sessionmaker() as session, session.begin():
        yield session


Svc = Annotated[Services, Depends(services)]
Db = Annotated[AsyncSession, Depends(db, scope="function")]


async def current_user(request: Request, session: Db) -> User | None:
    return await session_user(session, request.cookies.get(SESSION_COOKIE))


CurrentUser = Annotated[User | None, Depends(current_user)]


def safe_continue(value: str | None, default: str = "/account") -> str:
    if not value or not value.startswith("/") or value.startswith("//") or "\\" in value:
        return default
    return value


def csrf_token(request: Request) -> str:
    existing = request.cookies.get(CSRF_COOKIE)
    if existing and len(existing) >= 32:
        return existing
    token = new_token(24)
    request.state.new_csrf = token
    return token


def csrf_ok(request: Request, submitted: str | None) -> bool:
    cookie = request.cookies.get(CSRF_COOKIE)
    return bool(cookie and submitted and constant_equals(cookie, submitted))


def lang_url(request: Request, locale: str) -> str:
    other = "en" if locale == "fa" else "fa"
    params = {k: v for k, v in request.query_params.items() if k != "lang"}
    params["lang"] = other
    return f"{request.url.path}?{urlencode(params)}"


def finish(request: Request, response: Response, locale: str) -> Response:
    svc = services(request)
    secure = svc.settings.secure_cookies
    new_csrf = getattr(request.state, "new_csrf", None)
    if new_csrf:
        response.set_cookie(
            CSRF_COOKIE, new_csrf, httponly=True, samesite="lax", secure=secure, path="/"
        )
    if request.query_params.get("lang") in LOCALES:
        response.set_cookie(
            LANG_COOKIE, locale, max_age=365 * 86400, samesite="lax", secure=secure, path="/"
        )
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "same-origin"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; img-src 'self' data:; style-src 'self'; font-src 'self'; script-src 'none'; "
        "form-action 'self' http: https:; frame-ancestors 'none'; base-uri 'none'"
    )
    return response


def page(
    request: Request,
    name: str,
    user: User | None,
    *,
    status: int = 200,
    active: str | None = None,
    **context: Any,
) -> Response:
    locale = detect(request, user.locale if user else None)
    notice = request.query_params.get("notice")
    flashes = list(context.pop("flashes", []))
    if notice and notice in STRINGS:
        flashes.append(("ok", t(locale, notice)))
    ctx = {
        "request": request,
        "locale": locale,
        "t": lambda key, **kw: t(locale, key, **kw),
        "user": user,
        "csrf": csrf_token(request),
        "lang_url": lang_url(request, locale),
        "active": active,
        "flashes": flashes,
        **context,
    }
    response = templates.TemplateResponse(request, f"pages/{name}.html", ctx, status_code=status)
    return finish(request, response, locale)


def redirect(request: Request, url: str, locale: str | None = None) -> Response:
    response = RedirectResponse(url, status_code=303)
    return finish(request, response, locale or detect(request))


def message_page(
    request: Request,
    user: User | None,
    heading_key: str,
    body_key: str | None = None,
    *,
    status: int = 200,
    action: tuple[str, str] | None = None,
) -> Response:
    locale = detect(request, user.locale if user else None)
    return page(
        request,
        "message",
        user,
        status=status,
        heading=t(locale, heading_key),
        body=t(locale, body_key) if body_key else None,
        action_label=t(locale, action[0]) if action else None,
        action_url=action[1] if action else None,
    )


def html_error(request: Request, user: User | None, key: str, status: int) -> Response:
    return message_page(request, user, key, status=status, action=("back", "/account"))


HTML = HTMLResponse
