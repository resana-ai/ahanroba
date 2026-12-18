from typing import Annotated, Any

from fastapi import APIRouter, Depends, Header, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from ahanroba_common.auth import Principal, principal_from_claims
from ahanroba_common.errors import Problem
from ahanroba_common.internal import ApiUnavailable
from ahanroba_search import indexer
from ahanroba_search import service as svc
from ahanroba_search.container import Services


def get_services(request: Request) -> Services:
    services: Services = request.app.state.services
    return services


ServicesDep = Annotated[Services, Depends(get_services)]


async def caller(
    services: ServicesDep, authorization: Annotated[str | None, Header()] = None
) -> Principal:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise Problem(401, "unauthenticated")
    token = authorization[7:].strip()
    principal = principal_from_claims(await services.verifier.verify(token), token, None)
    if not principal.is_service or principal.client_id not in services.settings.allowed_clients:
        raise Problem(403, "forbidden", detail="ahanroba-search is internal to Ahanroba")
    return principal


Caller = Annotated[Principal, Depends(caller)]
router = APIRouter(prefix="/internal/v1", tags=["internal"])


class TenantIn(BaseModel):
    tenant_id: str


class IdsIn(TenantIn):
    ids: list[str]


def _sensitive(exc: svc.SensitiveRejected) -> JSONResponse:
    return JSONResponse(
        {
            "code": "sensitive_filter_rejected",
            "detail": "Search never filters on gender, age, marital status, religion, ethnicity, military service or photos.",
            "rejected": exc.rejected,
        },
        status_code=422,
    )


@router.post("/search", response_model=None)
async def search(
    body: svc.SearchRequest, services: ServicesDep, _: Caller
) -> dict[str, Any] | JSONResponse:
    try:
        return await svc.search(services, body)
    except svc.SensitiveRejected as exc:
        return _sensitive(exc)


@router.get("/search/{search_id}", response_model=None)
async def page(
    search_id: str,
    services: ServicesDep,
    _: Caller,
    tenant_id: Annotated[str, Query()],
    user_id: Annotated[str, Query()],
    cursor: str | None = None,
) -> dict[str, Any]:
    try:
        return await svc.page(services, search_id, cursor, tenant_id, user_id)
    except svc.SearchExpired as exc:
        raise Problem(404, "not-found", detail="search expired") from exc


@router.post("/search/parse", response_model=None)
async def parse(
    body: svc.ParseRequest, services: ServicesDep, _: Caller
) -> dict[str, Any] | JSONResponse:
    try:
        parsed = await svc.parse(services, body.query, body.tenant_id, body.locale)
    except svc.SensitiveRejected as exc:
        return _sensitive(exc)
    return {
        "parsed_filters": parsed.filters,
        "semantic_text": parsed.semantic_text,
        "degraded": parsed.degraded,
    }


@router.post("/index/rebuild")
async def rebuild(body: TenantIn, services: ServicesDep, _: Caller) -> dict[str, int]:
    try:
        return {"indexed": await indexer.rebuild(services, body.tenant_id)}
    except ApiUnavailable as exc:
        raise Problem(503, "api-unavailable") from exc


@router.post("/index/docs")
async def index_docs(body: IdsIn, services: ServicesDep, _: Caller) -> dict[str, int]:
    return await indexer.index_ids(services, body.tenant_id, body.ids)


@router.get("/index/stats")
async def stats(
    services: ServicesDep, _: Caller, tenant_id: Annotated[str, Query()]
) -> dict[str, int]:
    return {"count": await services.index.count(tenant_id)}
