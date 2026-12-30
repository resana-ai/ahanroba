from typing import Annotated, Any, Literal

from fastapi import APIRouter, Body, Depends, Query, Response, status

from ahanroba_api.api.deps import (
    ComplianceRead,
    ComplianceWrite,
    ExportsWrite,
    Idem,
    Member,
    Reports,
    SettingsWrite,
)
from ahanroba_api.context import Ctx, requires
from ahanroba_api.db import tenant_session
from ahanroba_api.domain.org_settings import (
    OrgSettings,
    OrgSettingsPatch,
    UserSettings,
    UserSettingsPatch,
)
from ahanroba_api.domain.roles import Action
from ahanroba_api.http import AhanrobaRoute, IfMatch, etag_for
from ahanroba_api.schemas.common import TalentSummary
from ahanroba_api.schemas.work import (
    CampaignOut,
    ExportIn,
    ExportOut,
    MemberInfo,
    MeOut,
    NotificationOut,
    NotificationsReadIn,
    OffLimitsIn,
    OffLimitsOut,
)
from ahanroba_api.services import admin as admin_svc
from ahanroba_api.services import compliance as compliance_svc
from ahanroba_api.services import workspace
from ahanroba_api.services.core import user_settings
from ahanroba_common.jsontypes import IsoDateTime

router = APIRouter(route_class=AhanrobaRoute)
Ops = Annotated[Ctx, Depends(requires("ahanroba.ops:read", Action.OPS))]
OpsWrite = Annotated[Ctx, Depends(requires("ahanroba.ops:write", Action.OPS))]


@router.get("/compliance/summary", tags=["compliance"])
async def summary(ctx: ComplianceRead) -> dict[str, Any]:
    return await compliance_svc.summary(ctx)


@router.post("/compliance/queue/search", tags=["compliance"])
async def search_queue(
    ctx: ComplianceWrite,
    queue: Annotated[Literal["unknown", "retention", "dsr"], Body()],
    q: Annotated[str, Body(max_length=100)] = "",
    offset: Annotated[int, Body(strict=True, ge=0, le=2147483647)] = 0,
    limit: Annotated[int, Body(strict=True, ge=1, le=101)] = 26,
) -> list[TalentSummary] | list[dict[str, Any]]:
    """Search private administrative queues before paging. Keep terms out of URLs."""
    if queue == "dsr":
        return await compliance_svc.dsr_list(ctx, q=q, offset=offset, limit=limit)
    return await compliance_svc.record_queue(
        ctx, limit, q=q, offset=offset, due_within=60 if queue == "retention" else None
    )


@router.get("/compliance/unknown", tags=["compliance"])
async def unknown(
    ctx: ComplianceWrite, limit: Annotated[int, Query(ge=1, le=500)] = 100
) -> list[TalentSummary]:
    return await compliance_svc.unknown_queue(ctx, limit)


@router.get("/compliance/retention", tags=["compliance"])
async def retention(
    ctx: ComplianceWrite,
    due_within: Annotated[int, Query(ge=1, le=365)] = 60,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
) -> list[TalentSummary]:
    return await compliance_svc.retention_due(ctx, due_within, limit)


@router.post(
    "/compliance/re-permission",
    status_code=status.HTTP_201_CREATED,
    tags=["compliance"],
    dependencies=[Idem],
)
async def re_permission(ctx: ComplianceWrite) -> CampaignOut:
    return await compliance_svc.re_permission_campaign(ctx)


@router.get("/compliance/dsr", tags=["compliance"])
async def dsr(ctx: ComplianceWrite) -> list[dict[str, Any]]:
    return await compliance_svc.dsr_list(ctx)


@router.get("/off-limits", tags=["compliance"])
async def off_limits(ctx: Member) -> list[OffLimitsOut]:
    return await workspace.list_off_limits(ctx)


@router.post(
    "/off-limits", status_code=status.HTTP_201_CREATED, tags=["compliance"], dependencies=[Idem]
)
async def add_off_limits(body: OffLimitsIn, ctx: ComplianceWrite) -> OffLimitsOut:
    return await workspace.create_off_limits(ctx, body)


@router.delete(
    "/off-limits/{entry_id}", status_code=status.HTTP_204_NO_CONTENT, tags=["compliance"]
)
async def remove_off_limits(entry_id: str, ctx: ComplianceWrite) -> None:
    await workspace.delete_off_limits(ctx, entry_id)


@router.get("/reports/{kind}", tags=["reports"])
async def report(
    kind: Literal["campaigns", "sources", "team", "pools", "freshness"],
    ctx: Reports,
    date_from: Annotated[IsoDateTime | None, Query(alias="from")] = None,
    date_to: Annotated[IsoDateTime | None, Query(alias="to")] = None,
) -> dict[str, Any]:
    return await admin_svc.report(ctx, kind, date_from, date_to)


@router.post(
    "/exports", status_code=status.HTTP_202_ACCEPTED, tags=["exports"], dependencies=[Idem]
)
async def create_export(body: ExportIn, ctx: ExportsWrite, response: Response) -> ExportOut:
    out = await admin_svc.create_export(ctx, body)
    response.headers["Location"] = f"/v1/exports/{out.id}"
    return out


@router.get("/exports/{export_id}", tags=["exports"])
async def get_export(export_id: str, ctx: ExportsWrite) -> ExportOut:
    return await admin_svc.get_export(ctx, export_id)


@router.get("/settings", tags=["settings"])
async def get_settings(ctx: SettingsWrite, response: Response) -> OrgSettings:
    settings, version = await admin_svc.get_org_settings(ctx)
    response.headers["ETag"] = etag_for(version)
    return settings


@router.patch("/settings", tags=["settings"])
async def patch_settings(
    ctx: SettingsWrite,
    response: Response,
    body: OrgSettingsPatch,
    if_match: IfMatch,
) -> OrgSettings:
    settings, version = await admin_svc.patch_org_settings(ctx, body, if_match)
    response.headers["ETag"] = etag_for(version)
    return settings


@router.get("/me", tags=["settings"])
async def me(ctx: Member) -> MeOut:
    return await admin_svc.me(ctx)


@router.get("/me/settings", tags=["settings"])
async def my_settings(ctx: Member, response: Response) -> UserSettings:
    settings, version = await user_settings(ctx.session, ctx.org_id, ctx.user_id)
    response.headers["ETag"] = etag_for(version)
    return settings


@router.patch("/me/settings", tags=["settings"])
async def patch_my_settings(
    ctx: Member, response: Response, body: UserSettingsPatch
) -> UserSettings:
    settings, version = await admin_svc.patch_user_settings(ctx, body)
    response.headers["ETag"] = etag_for(version)
    return settings


@router.get("/members", tags=["settings"])
async def members(ctx: Member) -> list[MemberInfo]:
    return await admin_svc.members(ctx)


@router.get("/usage", tags=["settings"])
async def usage(ctx: Member) -> dict[str, Any]:
    return await admin_svc.usage(ctx)


@router.get("/notifications", tags=["settings"])
async def notifications(
    ctx: Member, unread: bool = False, limit: Annotated[int, Query(ge=1, le=100)] = 30
) -> list[NotificationOut]:
    return await workspace.notifications(ctx, unread, limit)


@router.post("/notifications/read", tags=["settings"])
async def mark_read(ctx: Member, body: NotificationsReadIn) -> dict[str, int]:
    return {"updated": await workspace.mark_read(ctx, body.ids)}


@router.get("/ops/abuse-signals", tags=["ops"])
async def abuse_signals(ctx: Ops) -> list[dict[str, Any]]:
    async with tenant_session(ctx.services.sessionmaker, None) as session:
        return await admin_svc.abuse_signals(ctx.services, session)


@router.post(
    "/ops/orgs/{org_id}/outreach-suspension",
    status_code=status.HTTP_201_CREATED,
    tags=["ops"],
    dependencies=[Idem],
)
async def suspend(
    org_id: str,
    ctx: OpsWrite,
    reason: Annotated[str, Body(embed=True, min_length=5, max_length=500)],
) -> dict[str, Any]:
    async with tenant_session(ctx.services.sessionmaker, None) as session:
        return await admin_svc.suspend(ctx.services, session, org_id, ctx.user_id, reason)


@router.delete("/ops/orgs/{org_id}/outreach-suspension", tags=["ops"])
async def lift(org_id: str, ctx: OpsWrite) -> dict[str, Any]:
    async with tenant_session(ctx.services.sessionmaker, None) as session:
        return await admin_svc.lift(ctx.services, session, org_id, ctx.user_id)
