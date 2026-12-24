import base64
import hashlib
from datetime import timedelta
from typing import Any
from urllib.parse import urlencode

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, Response
from sqlalchemy import select, update

from ahanroba_common.ids import new_id
from resana_core.i18n import LOCALES
from resana_core.models import AuthCode, OAuthClient, RefreshToken, User
from resana_core.security import constant_equals, new_token, sha256, utcnow, verify_password
from resana_core.services import identity
from resana_core.web.common import (
    SESSION_COOKIE,
    CurrentUser,
    Db,
    Svc,
    html_error,
    message_page,
    redirect,
)

router = APIRouter(include_in_schema=False)
OIDC_SCOPES = {"openid", "profile", "email", "offline_access"}
CODE_TTL = timedelta(minutes=2)


def _issuer(svc: Svc) -> str:
    return svc.settings.public_url.rstrip("/")


@router.get("/.well-known/openid-configuration")
async def discovery(svc: Svc) -> dict[str, Any]:
    base = _issuer(svc)
    return {
        "issuer": base,
        "authorization_endpoint": f"{base}/oauth/authorize",
        "token_endpoint": f"{base}/oauth/token",
        "userinfo_endpoint": f"{base}/oauth/userinfo",
        "jwks_uri": f"{base}/oauth/jwks",
        "revocation_endpoint": f"{base}/oauth/revoke",
        "end_session_endpoint": f"{base}/oauth/logout",
        "response_types_supported": ["code"],
        "grant_types_supported": ["authorization_code", "refresh_token", "client_credentials"],
        "code_challenge_methods_supported": ["S256"],
        "token_endpoint_auth_methods_supported": [
            "client_secret_basic",
            "client_secret_post",
            "none",
        ],
        "subject_types_supported": ["public"],
        "id_token_signing_alg_values_supported": ["RS256"],
        "scopes_supported": sorted(OIDC_SCOPES),
        "ui_locales_supported": list(LOCALES),
        "claims_supported": ["sub", "name", "name_en", "email", "email_verified", "locale"],
    }


@router.get("/oauth/jwks")
async def jwks(svc: Svc) -> JSONResponse:
    return JSONResponse(svc.keys.jwks(), headers={"Cache-Control": "public, max-age=300"})


def granted_scopes(requested: str, client: OAuthClient, user: User | None) -> list[str]:
    allowed = set(client.scopes or [])
    out: list[str] = []
    for item in requested.split():
        if item in OIDC_SCOPES:
            out.append(item)
            continue
        matches = [
            s
            for s in sorted(allowed)
            if s == item or s.startswith(f"{item}.") or s.startswith(f"{item}:")
        ]
        out.extend(matches)
    result = list(dict.fromkeys(out))
    if user is None or not user.is_ops:
        result = [s for s in result if ".ops:" not in s]
    return result


@router.get("/oauth/authorize")
async def authorize(request: Request, session: Db, user: CurrentUser) -> Response:
    q = request.query_params
    client = await session.get(OAuthClient, q.get("client_id", ""))
    redirect_uri = q.get("redirect_uri", "")
    if (
        client is None
        or "authorization_code" not in (client.grant_types or [])
        or redirect_uri not in (client.redirect_uris or [])
    ):
        return html_error(request, user, "error.client", 400)
    state = q.get("state", "")
    if (
        q.get("response_type") != "code"
        or q.get("code_challenge_method", "S256") != "S256"
        or not q.get("code_challenge")
    ):
        return redirect(
            request, f"{redirect_uri}?{urlencode({'error': 'invalid_request', 'state': state})}"
        )
    if user is None or q.get("prompt") == "login":
        params = {k: v for k, v in q.items() if k != "prompt"}
        locale = q.get("ui_locales", "").split(" ")[0]
        target = f"/oauth/authorize?{urlencode(params)}"
        lang = f"&lang={locale}" if locale in LOCALES else ""
        return redirect(request, f"/signin?{urlencode({'continue': target})}{lang}")
    raw = new_token(32)
    session.add(
        AuthCode(
            code_hash=sha256(raw),
            client_id=client.client_id,
            user_id=user.id,
            redirect_uri=redirect_uri,
            code_challenge=q["code_challenge"],
            scope=" ".join(granted_scopes(q.get("scope", "openid"), client, user)),
            nonce=q.get("nonce"),
            expires_at=utcnow() + CODE_TTL,
        )
    )
    return redirect(request, f"{redirect_uri}?{urlencode({'code': raw, 'state': state})}")


async def _client_auth(request: Request, session: Db, form: Any) -> OAuthClient | None:
    header = request.headers.get("authorization", "")
    client_id, secret = "", ""
    if header.lower().startswith("basic "):
        try:
            client_id, _, secret = base64.b64decode(header[6:]).decode().partition(":")
        except ValueError:
            return None
    else:
        client_id, secret = str(form.get("client_id", "")), str(form.get("client_secret", ""))
    client = await session.get(OAuthClient, client_id)
    if client is None:
        return None
    if client.kind == "confidential" and (
        not client.secret_hash or not secret or not verify_password(client.secret_hash, secret)
    ):
        return None
    return client


def _error(code: str, status: int = 400, description: str | None = None) -> JSONResponse:
    body = {"error": code}
    if description:
        body["error_description"] = description
    return JSONResponse(body, status_code=status, headers={"Cache-Control": "no-store"})


async def _issue_user_tokens(
    svc: Svc, session: Db, client: OAuthClient, user: User, scope: str, nonce: str | None
) -> dict[str, Any]:
    ttl = svc.settings.access_token_ttl_s
    access = svc.keys.sign(
        {
            "sub": user.id,
            "aud": list(client.audience or [client.client_id]),
            "scope": scope,
            "client_id": client.client_id,
            "azp": client.client_id,
            "token_use": "user",
        },
        ttl,
    )
    orgs = await identity.memberships(session, user.id)
    id_claims: dict[str, Any] = {
        "sub": user.id,
        "aud": client.client_id,
        "azp": client.client_id,
        "name": user.name,
        "name_en": user.name_en,
        "email": user.email,
        "email_verified": user.email_verified_at is not None,
        "locale": user.locale,
        "orgs": {o.org.id: o.role for o in orgs},
    }
    if nonce:
        id_claims["nonce"] = nonce
    raw_refresh = new_token(40)
    session.add(
        RefreshToken(
            id=new_id("rt"),
            token_hash=sha256(raw_refresh),
            user_id=user.id,
            client_id=client.client_id,
            scope=scope,
            expires_at=utcnow() + timedelta(seconds=svc.settings.refresh_token_ttl_s),
        )
    )
    return {
        "access_token": access,
        "token_type": "Bearer",
        "expires_in": ttl,
        "scope": scope,
        "id_token": svc.keys.sign(id_claims, ttl),
        "refresh_token": raw_refresh,
    }


@router.post("/oauth/token")
async def token(request: Request, session: Db, svc: Svc) -> JSONResponse:
    form = await request.form()
    grant = str(form.get("grant_type", ""))
    client = await _client_auth(request, session, form)
    if client is None:
        return _error("invalid_client", 401)
    if grant not in (client.grant_types or []):
        return _error("unauthorized_client")
    if grant == "authorization_code":
        code = await session.scalar(
            select(AuthCode)
            .where(AuthCode.code_hash == sha256(str(form.get("code", ""))))
            .with_for_update()
        )
        if (
            code is None
            or code.used_at is not None
            or code.expires_at < utcnow()
            or code.client_id != client.client_id
        ):
            return _error("invalid_grant")
        code.used_at = utcnow()
        verifier = str(form.get("code_verifier", ""))
        challenge = (
            base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
            .decode()
            .rstrip("=")
        )
        if (
            not constant_equals(challenge, code.code_challenge)
            or str(form.get("redirect_uri", "")) != code.redirect_uri
        ):
            return _error("invalid_grant", description="PKCE verification or redirect_uri mismatch")
        user = await session.get(User, code.user_id)
        if user is None or user.status != "active":
            return _error("invalid_grant")
        return JSONResponse(
            await _issue_user_tokens(svc, session, client, user, code.scope, code.nonce),
            headers={"Cache-Control": "no-store"},
        )
    if grant == "refresh_token":
        row = await session.scalar(
            select(RefreshToken)
            .where(RefreshToken.token_hash == sha256(str(form.get("refresh_token", ""))))
            .with_for_update()
        )
        if row is None or row.client_id != client.client_id or row.expires_at < utcnow():
            return _error("invalid_grant")
        reused = row.revoked_at is not None
        grace = timedelta(seconds=svc.settings.refresh_reuse_grace_s)
        if row.revoked_at is not None and (
            row.replaced_by is None or utcnow() - row.revoked_at > grace
        ):
            await session.execute(
                update(RefreshToken)
                .where(
                    RefreshToken.user_id == row.user_id,
                    RefreshToken.client_id == row.client_id,
                    RefreshToken.revoked_at.is_(None),
                )
                .values(revoked_at=utcnow())
            )
            return _error("invalid_grant", description="refresh token reuse detected")
        user = await session.get(User, row.user_id)
        if user is None or user.status != "active":
            return _error("invalid_grant")
        issued = await _issue_user_tokens(svc, session, client, user, row.scope, None)
        if not reused:
            row.revoked_at = utcnow()
            row.replaced_by = sha256(issued["refresh_token"])[:40]
        return JSONResponse(issued, headers={"Cache-Control": "no-store"})
    if grant == "client_credentials":
        requested = str(form.get("scope", "")).split()
        allowed = list(client.scopes or [])
        scopes = [
            s
            for s in allowed
            if not requested
            or s in requested
            or any(s.startswith(f"{r}.") or s.startswith(f"{r}:") for r in requested)
        ]
        ttl = svc.settings.service_token_ttl_s
        access = svc.keys.sign(
            {
                "sub": client.client_id,
                "aud": list(client.audience or []),
                "scope": " ".join(scopes),
                "client_id": client.client_id,
                "token_use": "service",
            },
            ttl,
        )
        return JSONResponse(
            {
                "access_token": access,
                "token_type": "Bearer",
                "expires_in": ttl,
                "scope": " ".join(scopes),
            },
            headers={"Cache-Control": "no-store"},
        )
    return _error("unsupported_grant_type")


@router.post("/oauth/revoke")
async def revoke(request: Request, session: Db) -> Response:
    form = await request.form()
    client = await _client_auth(request, session, form)
    if client is None:
        return _error("invalid_client", 401)
    await session.execute(
        update(RefreshToken)
        .where(
            RefreshToken.token_hash == sha256(str(form.get("token", ""))),
            RefreshToken.client_id == client.client_id,
        )
        .values(revoked_at=utcnow())
    )
    return Response(status_code=200)


@router.get("/oauth/userinfo")
async def userinfo(request: Request, session: Db, svc: Svc) -> JSONResponse:
    header = request.headers.get("authorization", "")
    if not header.lower().startswith("bearer "):
        return JSONResponse(
            {"error": "invalid_token"}, status_code=401, headers={"WWW-Authenticate": "Bearer"}
        )
    try:
        claims = svc.keys.verify(header[7:])
    except Exception:
        return JSONResponse(
            {"error": "invalid_token"},
            status_code=401,
            headers={"WWW-Authenticate": 'Bearer error="invalid_token"'},
        )
    if claims.get("token_use") != "user":
        return JSONResponse({"error": "invalid_token"}, status_code=401)
    user = await session.get(User, str(claims["sub"]))
    if user is None or user.status != "active":
        return JSONResponse({"error": "invalid_token"}, status_code=401)
    return JSONResponse(
        identity.userinfo(user, await identity.memberships(session, user.id)),
        headers={"Cache-Control": "no-store"},
    )


@router.get("/oauth/logout")
async def logout(request: Request, session: Db, user: CurrentUser) -> Response:
    await identity.end_session(session, request.cookies.get(SESSION_COOKIE))
    target = request.query_params.get("post_logout_redirect_uri")
    client_id = request.query_params.get("client_id")
    allowed = False
    if target:
        clients = (
            [await session.get(OAuthClient, client_id)]
            if client_id
            else list((await session.scalars(select(OAuthClient))).all())
        )
        allowed = any(
            c is not None and target in (c.post_logout_redirect_uris or []) for c in clients
        )
    response = (
        redirect(request, target)
        if target and allowed
        else message_page(request, None, "nav.signout", action=("signin.submit", "/signin"))
    )
    response.delete_cookie(SESSION_COOKIE, path="/")
    return response
