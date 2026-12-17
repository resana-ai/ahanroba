import html
from typing import Literal

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse

from ahanroba_api.campaigns.lifecycle import preference_path
from ahanroba_api.context import ServicesDep
from ahanroba_api.domain import texts
from ahanroba_api.schemas.public import (
    AckOut,
    DataRequestOut,
    LinkRequestIn,
    OneTapOut,
    OtpRequestIn,
    OtpRequestOut,
    OtpVerifyIn,
    PreferencePageOut,
    PreferenceUpdateIn,
)
from ahanroba_api.services import preferences
from ahanroba_common.errors import request_lang
from ahanroba_common.ratelimit import Limit, enforce

router = APIRouter(prefix="/public", tags=["public"])
PAGE_LIMIT = Limit("public_page", 30, 60)
OTP_LIMIT = Limit("public_otp", 5, 3600)


def _ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for", "")
    return forwarded.split(",")[0].strip() or (request.client.host if request.client else "unknown")


@router.get("/preferences/{token}")
async def page(token: str, request: Request, services: ServicesDep) -> PreferencePageOut:
    await enforce(services.redis, PAGE_LIMIT, _ip(request))
    return await preferences.page(services, token, request_lang(request))


@router.post("/preferences/{token}")
async def update(
    token: str, body: PreferenceUpdateIn, request: Request, services: ServicesDep
) -> PreferencePageOut:
    await enforce(services.redis, PAGE_LIMIT, _ip(request))
    return await preferences.update(services, token, body, request_lang(request))


@router.post("/preferences/{token}/unsubscribe")
async def one_click(token: str, request: Request, services: ServicesDep) -> AckOut:
    await enforce(services.redis, PAGE_LIMIT, _ip(request))
    return await preferences.one_click_unsubscribe(services, token, request_lang(request))


@router.post("/preferences/{token}/otp")
async def otp(
    token: str, body: OtpRequestIn, request: Request, services: ServicesDep
) -> OtpRequestOut:
    await enforce(services.redis, OTP_LIMIT, token)
    return await preferences.request_otp(services, token, body.kind, request_lang(request))


@router.post("/preferences/{token}/data-request")
async def data_request(
    token: str, body: OtpVerifyIn, request: Request, services: ServicesDep
) -> DataRequestOut:
    await enforce(services.redis, OTP_LIMIT, f"verify:{token}")
    return await preferences.verify_otp(services, token, body, request_lang(request))


_ONE_TAP_PAGE = """<!doctype html><html lang="{lang}" dir="{dir}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title}</title><style>body{{margin:0;min-height:100dvh;display:grid;place-items:center;background:#F6F4EF;color:#0B1020;font-family:Vazirmatn,Tahoma,sans-serif;line-height:1.9}}
main{{max-width:28rem;margin:1rem;padding:2rem;border-radius:20px;background:#fff;box-shadow:0 18px 48px -18px rgba(56,189,248,.45);text-align:center}}
.bar{{height:4px;border-radius:4px;background:linear-gradient(270deg,#FF9A4D,#FF5C47,#8B5CF6,#38BDF8);margin-bottom:1.5rem}}a{{color:#0369A1}}</style></head>
<body><main><div class="bar"></div><p role="status">{message}</p><p><a href="{preferences}">{manage}</a></p></main></body></html>"""


@router.get("/r/{token}", response_class=HTMLResponse)
async def one_tap(
    token: str,
    request: Request,
    services: ServicesDep,
    a: Literal["interested", "not_now", "unsubscribe"],
) -> HTMLResponse:
    await enforce(services.redis, PAGE_LIMIT, _ip(request))
    out: OneTapOut = await preferences.one_tap(services, token, a, request_lang(request))
    return HTMLResponse(
        _ONE_TAP_PAGE.format(
            lang=out.locale,
            dir="rtl" if out.locale == "fa" else "ltr",
            title="آهنربا" if out.locale == "fa" else "Ahanroba",
            message=html.escape(out.message),
            manage=texts.text("preferences.manage", out.locale),
            preferences=preference_path(token, out.locale),
        )
    )


@router.post("/link-requests", status_code=202)
async def link_requests(body: LinkRequestIn, request: Request, services: ServicesDep) -> AckOut:
    await enforce(services.redis, PAGE_LIMIT, _ip(request))
    return await preferences.link_request(services, body, request_lang(request))
