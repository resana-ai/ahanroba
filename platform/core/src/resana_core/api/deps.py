from dataclasses import dataclass
from typing import Annotated, Any

from fastapi import Depends, Header, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from resana_core.errors import ApiError
from resana_core.keys import TokenError
from resana_core.models import IdempotencyEntry
from resana_core.services import identity
from resana_core.web.common import Db, Svc

PLATFORM_AUDIENCE = "resana-platform"


@dataclass(frozen=True, slots=True)
class Caller:
    sub: str
    client_id: str
    kind: str
    scopes: frozenset[str]

    @property
    def is_service(self) -> bool:
        return self.kind == "service"

    @property
    def product(self) -> str:
        return self.client_id.split("-", 1)[0] if self.client_id else "core"


async def caller(request: Request, svc: Svc) -> Caller:
    header = request.headers.get("authorization", "")
    if not header.lower().startswith("bearer "):
        raise ApiError(401, "unauthenticated")
    try:
        claims = svc.keys.verify(header[7:], audience=PLATFORM_AUDIENCE)
    except TokenError as exc:
        raise ApiError(401, "invalid-token") from exc
    scope = claims.get("scope") or ""
    return Caller(
        sub=str(claims["sub"]),
        client_id=str(claims.get("client_id") or claims.get("azp") or ""),
        kind=str(claims.get("token_use") or "user"),
        scopes=frozenset(scope.split() if isinstance(scope, str) else scope),
    )


CallerDep = Annotated[Caller, Depends(caller)]
OrgHeader = Annotated[str | None, Header(alias="X-Resana-Org")]
IdemHeader = Annotated[str | None, Header(alias="Idempotency-Key")]


async def require_service(who: CallerDep) -> Caller:
    if not who.is_service:
        raise ApiError(403, "forbidden", "service credentials are required")
    return who


ServiceCaller = Annotated[Caller, Depends(require_service)]


async def org_access(session: AsyncSession, who: Caller, org_id: str | None) -> str:
    if not org_id:
        raise ApiError(400, "org-required")
    if who.is_service:
        return org_id
    if await identity.role_in(session, who.sub, org_id) is None:
        raise ApiError(403, "forbidden", "not a member of this organization")
    return org_id


def idem_scope(request: Request, who: Caller, key: str | None) -> str | None:
    return f"{who.client_id}:{request.url.path}:{key}" if key else None


async def replay(session: Db, scope: str | None) -> dict[str, Any] | None:
    if scope is None:
        return None
    row = await session.scalar(select(IdempotencyEntry).where(IdempotencyEntry.scope == scope))
    return dict(row.response) if row else None


def remember(session: AsyncSession, scope: str | None, response: dict[str, Any]) -> dict[str, Any]:
    if scope is not None:
        session.add(IdempotencyEntry(scope=scope[:300], response=response))
    return response
