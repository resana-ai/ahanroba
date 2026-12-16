import asyncio
import time
from dataclasses import dataclass, field
from typing import Any

import httpx
import jwt

from ahanroba_common.errors import Problem


@dataclass(frozen=True, slots=True)
class Actor:
    """Who acts for the token's subject (the RFC 8693 ``act`` claim).

    Resana Core's MCP gateway sends delegated tokens whose ``act`` names its agent runtime and
    the agent run: ``{"sub": "resana-core", "run": "run_..."}``.
    """

    sub: str
    run_id: str | None = None

    def as_meta(self) -> dict[str, str]:
        return {"via": self.sub, **({"agent_run": self.run_id} if self.run_id else {})}


@dataclass(frozen=True, slots=True)
class Principal:
    sub: str
    scopes: frozenset[str]
    org_id: str | None = None
    role: str | None = None
    client_id: str | None = None
    is_service: bool = False
    token: str | None = field(default=None, repr=False, compare=False)
    actor: Actor | None = None

    def has_scope(self, scope: str) -> bool:
        return scope in self.scopes

    @property
    def is_delegated(self) -> bool:
        """An agent acts with this person's rights; it cannot make their decisions."""
        return self.actor is not None


class JwtVerifier:
    def __init__(
        self,
        jwks_url: str,
        issuer: str,
        audience: str | list[str],
        *,
        jwks: dict[str, Any] | None = None,
        ttl: float = 300,
    ) -> None:
        self._jwks_url = jwks_url
        self._issuer = issuer.rstrip("/")
        self._audience = audience
        self._static = jwks
        self._ttl = ttl
        self._cache: tuple[float, jwt.PyJWKSet] | None = None
        self._lock = asyncio.Lock()

    async def _keyset(self, *, refresh: bool = False) -> jwt.PyJWKSet:
        if self._static is not None:
            return jwt.PyJWKSet.from_dict(self._static)
        async with self._lock:
            now = time.monotonic()
            if refresh or self._cache is None or now - self._cache[0] > self._ttl:
                async with httpx.AsyncClient(timeout=5) as client:
                    resp = await client.get(self._jwks_url)
                    resp.raise_for_status()
                self._cache = (now, jwt.PyJWKSet.from_dict(resp.json()))
            return self._cache[1]

    async def verify(self, token: str) -> dict[str, Any]:
        try:
            kid = jwt.get_unverified_header(token).get("kid")
            keyset = await self._keyset()
            key = next((k for k in keyset.keys if k.key_id == kid), None)
            if key is None:
                keyset = await self._keyset(refresh=True)
                key = next((k for k in keyset.keys if k.key_id == kid), None)
            if key is None:
                raise Problem(401, "invalid-token", detail="Unknown signing key")
            claims: dict[str, Any] = jwt.decode(
                token,
                key.key,
                algorithms=["RS256", "ES256"],
                audience=self._audience,
                issuer=self._issuer,
                options={"require": ["exp", "iat", "sub"]},
            )
        except (jwt.PyJWTError, httpx.HTTPError) as exc:
            raise Problem(401, "invalid-token") from exc
        return claims


def actor_from_claims(claims: dict[str, Any]) -> Actor | None:
    """The current actor of a delegated token; ``act`` without a subject is rejected."""
    act = claims.get("act")
    if act is None:
        return None
    if not isinstance(act, dict) or not act.get("sub"):
        raise Problem(401, "invalid-token", detail="Malformed act claim")
    run = act.get("run") or act.get("run_id")
    return Actor(sub=str(act["sub"]), run_id=str(run) if run else None)


def principal_from_claims(claims: dict[str, Any], token: str, org_id: str | None) -> Principal:
    # Core's delegated tokens carry the active organization in the signed claims.
    # A caller may repeat that selection, never override it.
    bound = claims.get("org_id")
    if bound is not None:
        if not isinstance(bound, str) or not bound or bound.strip() != bound:
            raise Problem(401, "invalid-token", detail="Invalid organization claim")
        if org_id is not None and org_id != bound:
            raise Problem(403, "forbidden", detail="Token belongs to a different organization")
        org_id = bound
    scope = claims.get("scope", "")
    scopes = frozenset(scope.split() if isinstance(scope, str) else scope)
    client_id = claims.get("client_id") or claims.get("azp")
    is_service = claims.get("token_use") == "service" or claims.get("sub") == client_id
    return Principal(
        sub=str(claims["sub"]),
        scopes=scopes,
        org_id=org_id,
        client_id=str(client_id) if client_id else None,
        is_service=bool(is_service),
        token=token,
        actor=actor_from_claims(claims),
    )


class ServiceTokenProvider:
    def __init__(self, token_url: str, client_id: str, client_secret: str, scope: str = "") -> None:
        self._url = token_url
        self._client_id = client_id
        self._secret = client_secret
        self._scope = scope
        self._token: tuple[float, str] | None = None
        self._lock = asyncio.Lock()

    async def token(self) -> str:
        async with self._lock:
            if self._token and self._token[0] - 60 > time.time():
                return self._token[1]
            async with httpx.AsyncClient(timeout=5) as client:
                resp = await client.post(
                    self._url,
                    data={"grant_type": "client_credentials", "scope": self._scope},
                    auth=(self._client_id, self._secret),
                )
                resp.raise_for_status()
                body = resp.json()
            self._token = (
                time.time() + float(body.get("expires_in", 300)),
                str(body["access_token"]),
            )
            return self._token[1]


class StaticTokenProvider:
    def __init__(self, token: str) -> None:
        self._token_value = token

    async def token(self) -> str:
        return self._token_value
