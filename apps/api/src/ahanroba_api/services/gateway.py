"""Ahanroba's tools on the shared Resana Core's MCP gateway, in the Resana Hire Stack.

Ahanroba keeps its own Core edition for sign-in and data. A workspace's ``kadr_org_id`` names
the company it is in the shared Core. When Ahanroba is linked to that Core, it registers its
tools there, so the browser companion and Resana Copilot can use them. On ``/mcp`` it accepts
the shared Core's agent tokens for a call made in a linked company: it acts as the workspace
member who has the caller's e-mail, with that member's own role. A company with no linked
workspace, or a caller who is not a member of it, is refused.
"""

import asyncio
import re
from typing import Any

import httpx
import jwt
import structlog
from sqlalchemy import text

from ahanroba_api.db import set_tenant
from ahanroba_api.mcp.catalog import CATALOG
from ahanroba_api.settings import Settings
from ahanroba_common.auth import (
    Actor,
    JwtVerifier,
    Principal,
    ServiceTokenProvider,
    actor_from_claims,
    principal_from_claims,
)
from ahanroba_common.errors import Problem

log = structlog.get_logger()

PRODUCT = "ahanroba"
AREAS = {
    "search": ("Search talent", "جست‌وجوی استعداد"),
    "talent": ("Talent records", "پرونده‌های استعداد"),
    "pools": ("Talent pools", "مخزن‌های استعداد"),
    "missions": ("Sourcing missions", "مأموریت‌های جذب"),
    "campaigns": ("Campaigns", "کمپین‌ها"),
    "inbox": ("Replies", "پاسخ‌ها"),
    "compliance": ("Compliance", "انطباق"),
}


def offered(settings: Settings) -> bool:
    """Ahanroba's tools are offered on the shared gateway only with the stack's link set up."""
    return bool(
        settings.ecosystem_mcp_url
        and settings.shared_core_url
        and settings.ecosystem_client_secret.get_secret_value()
    )


def verifier(settings: Settings) -> JwtVerifier | None:
    core, issuer = settings.shared_core_url, settings.shared_core_issuer
    if not offered(settings) or core is None or issuer is None:
        return None
    return JwtVerifier(f"{core}/.well-known/jwks.json", issuer, PRODUCT)


def _scope(name: str) -> dict[str, str]:
    area, _, access = name.removeprefix(f"{PRODUCT}.").partition(":")
    en, fa = AREAS.get(area, (area, area))
    verb_en, verb_fa = ("change", "تغییر") if access == "write" else ("read", "خواندن")
    return {
        "name": name,
        "description_en": f"Ahanroba: {en.lower()}, {verb_en}",
        "description_fa": f"آهن‌ربا: {verb_fa} {fa}",
    }


def manifest(settings: Settings) -> dict[str, Any]:
    scopes = sorted({scope for _, scope in CATALOG.values()})
    return {
        "name_fa": "آهن‌ربا",
        "name_en": "Ahanroba",
        "app_url": settings.public_url,
        "scopes": [_scope(name) for name in scopes],
        "agent_scopes": scopes,
        "gateway": {"base_url": str(settings.ecosystem_mcp_url).rstrip("/")},
        "actions": {name: cls for name, (cls, _) in CATALOG.items()},
    }


async def register(settings: Settings, http: httpx.AsyncClient) -> None:
    """Register (or refresh) Ahanroba's manifest in the shared Core; safe to repeat."""
    secret = settings.ecosystem_client_secret.get_secret_value()
    token = await http.post(
        str(settings.ecosystem_token_url),
        data={"grant_type": "client_credentials", "scope": "platform"},
        auth=(settings.ecosystem_client_id, secret),
    )
    token.raise_for_status()
    access = token.json()["access_token"]
    done = await http.put(
        f"{settings.shared_core_url}/platform/v1/products/{PRODUCT}",
        json=manifest(settings),
        headers={"Authorization": f"Bearer {access}"},
    )
    done.raise_for_status()


async def keep_registered(settings: Settings, stop: asyncio.Event) -> None:
    """Retry registration in the background until it works, so a Core that is still starting
    never blocks Ahanroba's own start."""
    wait = 2.0
    async with httpx.AsyncClient(timeout=10) as http:
        while not stop.is_set():
            try:
                await register(settings, http)
            except (httpx.HTTPError, KeyError, ValueError) as exc:
                log.warning("gateway_registration_failed", error=type(exc).__name__, retry_s=wait)
            else:
                log.info("gateway_registered", tools=len(CATALOG))
                return
            try:
                await asyncio.wait_for(stop.wait(), timeout=wait)
            except TimeoutError:
                wait = min(wait * 2, 60.0)


def from_shared_core(settings: Settings, token: str) -> bool:
    issuer = settings.shared_core_issuer
    if not issuer or not offered(settings):
        return False
    try:
        claimed = jwt.decode(token, options={"verify_signature": False}).get("iss")
    except jwt.PyJWTError:
        return False
    return str(claimed or "").rstrip("/") == issuer


async def linked_workspaces(services: Any, company: str) -> list[str]:
    async with services.sessionmaker() as session, session.begin():
        await set_tenant(session, None)
        rows = await session.execute(
            text("select tenant_id from org_settings where settings->>'kadr_org_id' = :company"),
            {"company": company},
        )
        return sorted(str(row[0]) for row in rows)


async def _core_member(settings: Settings, subject: str, company: str) -> dict[str, Any]:
    """Resolve a v2 exchange subject only in a company with an active installation."""
    if not settings.ecosystem_token_url or not re.fullmatch(r"[A-Za-z0-9_-]+", subject):
        raise Problem(403, "forbidden")
    credentials = ServiceTokenProvider(
        settings.ecosystem_token_url,
        settings.ecosystem_client_id,
        settings.ecosystem_client_secret.get_secret_value(),
        scope="core.people:read",
    )
    try:
        access = await credentials.token()
        async with httpx.AsyncClient(timeout=5) as http:
            response = await http.get(
                f"{settings.shared_core_url}/platform/v1/users/{subject}",
                headers={"Authorization": f"Bearer {access}"},
            )
        if response.status_code in {403, 404}:
            raise Problem(403, "forbidden")
        response.raise_for_status()
        member = response.json()
    except (httpx.HTTPError, KeyError, ValueError) as exc:
        raise Problem(503, "core-unavailable") from exc
    if (
        not isinstance(member, dict)
        or member.get("id") != subject
        or not isinstance(member.get("orgs"), list)
        or not any(isinstance(org, dict) and org.get("id") == company for org in member["orgs"])
    ):
        raise Problem(403, "forbidden", detail="No active membership in this company")
    return member


async def federated_principal(services: Any, token: str, company: str | None) -> Principal:
    """The Ahanroba member a shared-Core agent token stands for, in the linked workspace."""
    check: JwtVerifier | None = getattr(services, "gateway_verifier", None)
    if check is None:
        raise Problem(401, "unauthenticated")
    claims = await check.verify(token)
    actor = actor_from_claims(claims)
    if claims.get("token_type") == "exchanged":
        # The v2 gateway sends the company in its signed token, without an org header.
        bound = claims.get("org_id")
        if not isinstance(bound, str) or not bound or (company is not None and company != bound):
            raise Problem(403, "forbidden", detail="The token is not for this company")
        if actor is None or actor.sub != "resana-core":
            raise Problem(403, "forbidden")
        company = bound
        identity = await _core_member(services.settings, str(claims["sub"]), company)
    else:
        orgs = claims.get("orgs")
        if not company or not isinstance(orgs, list) or company not in orgs:
            raise Problem(403, "forbidden", detail="The token is not for this company")
        if actor is None and claims.get("resana_actor") == "agent":
            actor = Actor(str(claims.get("client_id") or "resana-gateway"))
        identity = claims
    if services.settings.one_core:
        # Same issuer and organization namespace. Use the signed subject directly.
        # tool_ctx still checks current membership, scopes and the local action role.
        member = principal_from_claims(claims, token, company)
        if member.is_service or claims.get("token_type") == "service":
            raise Problem(403, "forbidden")
        return Principal(
            sub=member.sub,
            scopes=member.scopes,
            org_id=company,
            client_id=member.client_id,
            actor=actor,
        )
    email = str(identity.get("email") or "").strip().lower()
    if not email or identity.get("email_verified") is not True:
        raise Problem(
            403, "forbidden", detail="The token names no verified e-mail to find the member by"
        )
    workspaces = await linked_workspaces(services, company)
    if not workspaces:
        raise Problem(403, "forbidden", detail="No Ahanroba workspace is linked to this company")
    found = [
        (workspace, str(member["user_id"]))
        for workspace in workspaces
        for member in await services.platform.org_members(workspace)
        if str(member.get("email") or "").strip().lower() == email
    ]
    if not found:
        raise Problem(
            403,
            "forbidden",
            detail="You are not a member of the Ahanroba workspace linked to this company",
        )
    if len(found) > 1:
        raise Problem(
            403, "forbidden", detail="Several Ahanroba workspaces are linked to this company"
        )
    workspace, user = found[0]
    scope = claims.get("scope", "")
    scopes = frozenset(scope.split() if isinstance(scope, str) else scope)
    client = claims.get("client_id") or claims.get("azp") or "resana-gateway"
    return Principal(
        sub=user,
        scopes=scopes,
        org_id=workspace,
        client_id=str(client),
        actor=actor,
        is_service=False,
        token=None,
    )
