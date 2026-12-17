from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass, replace
from typing import Annotated

from fastapi import Depends, Header, Request
from sqlalchemy.ext.asyncio import AsyncSession

from ahanroba_api.container import Services
from ahanroba_api.db import bind_tenant, mark_actor
from ahanroba_api.domain.enums import Role
from ahanroba_api.domain.roles import Action, can
from ahanroba_api.http import idempotency_guard, receipt_session
from ahanroba_common.auth import Principal, principal_from_claims
from ahanroba_common.crypto import body_hash
from ahanroba_common.errors import Problem, request_lang
from ahanroba_common.platform import CoreError, CoreUnavailable

# The principal the MCP server verified, on a request it makes to a route of this same process.
# It lives in the ASGI scope, which nothing outside the process can write.
CARRIED = "ahanroba.principal"


def get_services(request: Request) -> Services:
    services: Services = request.app.state.services
    return services


ServicesDep = Annotated[Services, Depends(get_services)]


def _bearer(authorization: str | None) -> str:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise Problem(401, "unauthenticated")
    return authorization[7:].strip()


async def current_principal(
    request: Request,
    services: ServicesDep,
    authorization: Annotated[str | None, Header()] = None,
    x_resana_org: Annotated[str | None, Header()] = None,
) -> Principal:
    carried = request.scope.get(CARRIED)
    if isinstance(carried, Principal):
        return carried
    token = _bearer(authorization)
    claims = await services.user_verifier.verify(token)
    return principal_from_claims(claims, token, x_resana_org)


async def resolve_role(services: Services, user_id: str, org_id: str) -> Role | None:
    key = f"authz:{user_id}:{org_id}"
    cached = await services.redis.get(key)
    if cached is not None:
        value = cached.decode() if isinstance(cached, bytes) else str(cached)
        return Role(value) if value != "-" else None
    try:
        result = await services.platform.authz_check(user_id, org_id)
    except CoreError as exc:
        if exc.status in {403, 404}:
            return None
        raise Problem(503, "core-unavailable") from exc
    except CoreUnavailable as exc:
        raise Problem(503, "core-unavailable") from exc
    role = result.get("role") if result.get("allowed") else None
    if role not in Role:
        role = None
    await services.redis.set(key, role or "-", ex=services.settings.authz_cache_s)
    return Role(role) if role else None


async def org_principal(
    services: ServicesDep, principal: Annotated[Principal, Depends(current_principal)]
) -> Principal:
    if principal.org_id is None:
        raise Problem(400, "org-required")
    role = await resolve_role(services, principal.sub, principal.org_id)
    if role is None:
        raise Problem(403, "forbidden", detail="Not a member of this organization")
    return replace(principal, role=role)


async def tenant_db(
    request: Request, services: ServicesDep, principal: Annotated[Principal, Depends(org_principal)]
) -> AsyncIterator[AsyncSession]:
    if getattr(request.state, "receipt_key", None):
        session = await receipt_session(request, services)
        bind_tenant(session, principal.org_id)
        mark_actor(session, principal)
        yield session
        await session.flush()
        return
    async with services.sessionmaker() as session:
        bind_tenant(session, principal.org_id)
        mark_actor(session, principal)
        async with session.begin():
            yield session


@dataclass
class Ctx:
    services: Services
    principal: Principal
    session: AsyncSession
    lang: str

    @property
    def org_id(self) -> str:
        if self.principal.org_id is None:
            raise Problem(400, "org-required")
        return self.principal.org_id

    @property
    def user_id(self) -> str:
        return self.principal.sub

    @property
    def role(self) -> Role:
        return Role(self.principal.role or Role.VIEWER)

    def can(self, action: Action) -> bool:
        return can(self.role, action)

    def require(self, action: Action) -> None:
        if not self.can(action):
            raise Problem(403, "forbidden", required_action=str(action))

    def require_person(self) -> None:
        """Decisions (approvals, brief sign-off) are made by people, never by an agent."""
        if self.principal.is_delegated:
            raise Problem(403, "human-decision-required")


def requires(scope: str, action: Action | None = None) -> Callable[..., Awaitable[Ctx]]:
    async def dependency(
        request: Request,
        services: ServicesDep,
        principal: Annotated[Principal, Depends(org_principal)],
        session: Annotated[AsyncSession, Depends(tenant_db, scope="function")],
    ) -> Ctx:
        if scope not in principal.scopes:
            raise Problem(403, "insufficient-scope", required_scope=scope)
        ctx = Ctx(services, principal, session, request_lang(request))
        if action is not None:
            ctx.require(action)
        key: str | None = getattr(request.state, "receipt_key", None)
        if key and not hasattr(request.state, "idempotency"):
            # Delegated calls must not replay a decision made by a person.
            caller = principal.sub
            if principal.actor is not None:
                caller += f":delegated:{principal.actor.sub}"
            await idempotency_guard(
                request,
                services,
                f"{principal.org_id}:{caller}:{request.url.path}",
                key,
                holder=session,
                tenant_id=ctx.org_id,
                authority=body_hash("\0".join((str(ctx.role), *sorted(principal.scopes))).encode()),
            )
        return ctx

    dependency.__dict__["scope"] = scope
    return dependency


async def service_principal(
    services: ServicesDep, authorization: Annotated[str | None, Header()] = None
) -> Principal:
    token = _bearer(authorization)
    claims = await services.service_verifier.verify(token)
    principal = principal_from_claims(claims, token, None)
    if not principal.is_service or principal.client_id not in services.settings.internal_clients:
        raise Problem(403, "forbidden", detail="Internal API is for Ahanroba services only")
    return principal


ServiceDep = Annotated[Principal, Depends(service_principal)]
