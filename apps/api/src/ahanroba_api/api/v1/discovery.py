from typing import Annotated, Any, Literal

from fastapi import APIRouter, Query, Response, status

from ahanroba_api.api.deps import (
    Idem,
    ImportsWrite,
    NetworkWrite,
    PoolsRead,
    PoolsWrite,
    SearchRead,
)
from ahanroba_api.domain.enums import PoolStage
from ahanroba_api.domain.roles import Action
from ahanroba_api.http import AhanrobaRoute, IfMatch, etag_for
from ahanroba_api.schemas.work import (
    CompleteIn,
    ContactRequestIn,
    ContactRequestOut,
    ErrorsOut,
    FilesIn,
    ImportCreate,
    ImportCreated,
    ImportOut,
    MappingIn,
    MemberOut,
    MembersAdded,
    MembersIn,
    NetworkProfileOut,
    ParseIn,
    ParseOut,
    PoolIn,
    PoolOut,
    PoolPatch,
    SavedSearchIn,
    SavedSearchOut,
    SavedSearchPatch,
    SearchIn,
    SearchOut,
    StageMoved,
    StageMoveIn,
    UploadPlan,
)
from ahanroba_api.services import imports as imports_svc
from ahanroba_api.services import network as network_svc
from ahanroba_api.services import pools as pools_svc
from ahanroba_api.services import search as search_svc
from ahanroba_api.services import workspace
from ahanroba_common.pagination import Page

router = APIRouter(route_class=AhanrobaRoute)
Limit_ = Annotated[int, Query(ge=1, le=100)]


@router.get("/imports", tags=["imports"])
async def list_imports(
    ctx: ImportsWrite,
    status_: Annotated[str | None, Query(alias="status")] = None,
    limit: Limit_ = 20,
    cursor: str | None = None,
) -> Page[ImportOut]:
    return await imports_svc.list_batches(ctx, status_, limit, cursor)


@router.post("/imports", status_code=status.HTTP_201_CREATED, tags=["imports"], dependencies=[Idem])
async def create_import(body: ImportCreate, ctx: ImportsWrite, response: Response) -> ImportCreated:
    out = await imports_svc.create(ctx, body)
    response.headers["Location"] = f"/v1/imports/{out.id}"
    return out


@router.get("/imports/{batch_id}", tags=["imports"])
async def get_import(batch_id: str, ctx: ImportsWrite, response: Response) -> ImportOut:
    out = await imports_svc.get(ctx, batch_id)
    response.headers["ETag"] = etag_for(out.version)
    return out


@router.post("/imports/{batch_id}/files", tags=["imports"], dependencies=[Idem])
async def import_files(batch_id: str, body: FilesIn, ctx: ImportsWrite) -> UploadPlan:
    return await imports_svc.more_files(ctx, batch_id, body.files)


@router.post("/imports/{batch_id}/files/{file_id}/complete", tags=["imports"], dependencies=[Idem])
async def complete_file(
    batch_id: str, file_id: str, body: CompleteIn, ctx: ImportsWrite
) -> ImportOut:
    return await imports_svc.complete_file(ctx, batch_id, file_id, body)


@router.put("/imports/{batch_id}/mapping", tags=["imports"])
async def mapping(batch_id: str, body: MappingIn, ctx: ImportsWrite) -> ImportOut:
    return await imports_svc.set_mapping(ctx, batch_id, body)


@router.post(
    "/imports/{batch_id}/commit",
    status_code=status.HTTP_202_ACCEPTED,
    tags=["imports"],
    dependencies=[Idem],
)
async def commit(batch_id: str, ctx: ImportsWrite, response: Response) -> ImportOut:
    out = await imports_svc.commit(ctx, batch_id)
    response.headers["Location"] = f"/v1/imports/{out.id}"
    return out


@router.post("/imports/{batch_id}/cancel", tags=["imports"], dependencies=[Idem])
async def cancel(batch_id: str, ctx: ImportsWrite) -> ImportOut:
    return await imports_svc.cancel(ctx, batch_id)


@router.post("/imports/{batch_id}/revert", tags=["imports"], dependencies=[Idem])
async def revert(batch_id: str, ctx: ImportsWrite) -> dict[str, Any]:
    return await imports_svc.revert(ctx, batch_id)


@router.get("/imports/{batch_id}/errors", tags=["imports"])
async def errors(batch_id: str, ctx: ImportsWrite) -> ErrorsOut:
    return await imports_svc.errors(ctx, batch_id)


@router.post("/search", tags=["search"])
async def search(body: SearchIn, ctx: SearchRead, response: Response) -> SearchOut:
    out, state = await search_svc.search(ctx, body)
    for key, value in state.headers().items():
        response.headers[key] = value
    return out


@router.post("/search/parse", tags=["search"])
async def parse(body: ParseIn, ctx: SearchRead) -> ParseOut:
    return await search_svc.parse(ctx, body)


@router.get("/search/{search_id}", tags=["search"])
async def search_page(search_id: str, ctx: SearchRead, cursor: str | None = None) -> SearchOut:
    return await search_svc.page(ctx, search_id, cursor)


@router.get("/saved-searches", tags=["search"])
async def saved(ctx: SearchRead) -> list[SavedSearchOut]:
    return await workspace.list_saved(ctx)


@router.post(
    "/saved-searches", status_code=status.HTTP_201_CREATED, tags=["search"], dependencies=[Idem]
)
async def create_saved(body: SavedSearchIn, ctx: SearchRead) -> SavedSearchOut:
    return await workspace.create_saved(ctx, body)


@router.patch("/saved-searches/{saved_id}", tags=["search"])
async def patch_saved(saved_id: str, body: SavedSearchPatch, ctx: SearchRead) -> SavedSearchOut:
    return await workspace.patch_saved(ctx, saved_id, body)


@router.delete(
    "/saved-searches/{saved_id}", status_code=status.HTTP_204_NO_CONTENT, tags=["search"]
)
async def delete_saved(saved_id: str, ctx: SearchRead) -> None:
    await workspace.delete_saved(ctx, saved_id)


@router.get("/network/profiles/{profile_id}", tags=["network"])
async def network_profile(profile_id: str, ctx: NetworkWrite) -> NetworkProfileOut:
    return await network_svc.view_profile(ctx, profile_id)


@router.get("/network/contact-requests", tags=["network"])
async def contact_requests(
    ctx: NetworkWrite,
    status_: Annotated[
        Literal["pending", "accepted", "declined", "expired", "withdrawn"] | None,
        Query(alias="status"),
    ] = None,
    limit: Limit_ = 20,
    cursor: str | None = None,
) -> Page[ContactRequestOut]:
    return await network_svc.list_requests(ctx, status_, limit, cursor)


@router.post(
    "/network/contact-requests",
    status_code=status.HTTP_201_CREATED,
    tags=["network"],
    dependencies=[Idem],
)
async def request_contact(body: ContactRequestIn, ctx: NetworkWrite) -> ContactRequestOut:
    return await network_svc.request_contact(ctx, body)


@router.get("/network/contact-requests/{request_id}", tags=["network"])
async def contact_request(request_id: str, ctx: NetworkWrite) -> ContactRequestOut:
    return await network_svc.get_request(ctx, request_id)


@router.post(
    "/network/contact-requests/{request_id}/withdraw", tags=["network"], dependencies=[Idem]
)
async def withdraw(request_id: str, ctx: NetworkWrite) -> ContactRequestOut:
    return await network_svc.withdraw(ctx, request_id)


@router.get("/pools", tags=["pools"])
async def list_pools(ctx: PoolsRead) -> list[PoolOut]:
    return await pools_svc.list_pools(ctx)


@router.post("/pools", status_code=status.HTTP_201_CREATED, tags=["pools"], dependencies=[Idem])
async def create_pool(body: PoolIn, ctx: PoolsWrite, response: Response) -> PoolOut:
    out = await pools_svc.create(ctx, body)
    response.headers["ETag"] = etag_for(out.version)
    return out


@router.get("/pools/{pool_id}", tags=["pools"])
async def get_pool(pool_id: str, ctx: PoolsRead, response: Response) -> PoolOut:
    out = await pools_svc.pool_out(ctx, pool_id)
    response.headers["ETag"] = etag_for(out.version)
    return out


@router.patch("/pools/{pool_id}", tags=["pools"])
async def patch_pool(
    pool_id: str,
    body: PoolPatch,
    ctx: PoolsWrite,
    response: Response,
    if_match: IfMatch,
) -> PoolOut:
    out = await pools_svc.update(ctx, pool_id, body, if_match)
    response.headers["ETag"] = etag_for(out.version)
    return out


@router.delete("/pools/{pool_id}", status_code=status.HTTP_204_NO_CONTENT, tags=["pools"])
async def delete_pool(pool_id: str, ctx: PoolsWrite) -> None:
    await pools_svc.remove(ctx, pool_id)


@router.get("/pools/{pool_id}/members", tags=["pools"])
async def members(
    pool_id: str,
    ctx: PoolsRead,
    limit: Limit_ = 50,
    cursor: str | None = None,
    stage: PoolStage | None = None,
) -> Page[MemberOut]:
    return await pools_svc.members(ctx, pool_id, limit, cursor, stage)


@router.post("/pools/{pool_id}/members", tags=["pools"], dependencies=[Idem])
async def add_members(pool_id: str, body: MembersIn, ctx: PoolsWrite) -> MembersAdded:
    if any(r.startswith("network:") for r in body.talent_refs):
        ctx.require(Action.NETWORK)
    return await pools_svc.add_members(ctx, pool_id, body.talent_refs, body.note)


@router.post("/pools/{pool_id}/members/stage", tags=["pools"], dependencies=[Idem])
async def move_members(pool_id: str, body: StageMoveIn, ctx: PoolsWrite) -> StageMoved:
    return await pools_svc.move(ctx, pool_id, body.talent_refs, body.stage)


@router.delete(
    "/pools/{pool_id}/members/{talent_ref}", status_code=status.HTTP_204_NO_CONTENT, tags=["pools"]
)
async def remove_member(pool_id: str, talent_ref: str, ctx: PoolsWrite) -> None:
    await pools_svc.remove_members(ctx, pool_id, [talent_ref])
