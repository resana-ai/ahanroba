from typing import Annotated

from fastapi import Depends, Request, Response

from ahanroba_api.context import Ctx, ServicesDep, org_principal, requires
from ahanroba_api.domain.roles import Action
from ahanroba_api.http import IdempotencyKey
from ahanroba_common.auth import Principal
from ahanroba_common.ratelimit import Limit, enforce

READS = Limit("reads", 120, 60)
WRITES = Limit("writes", 60, 60)


async def seat_limits(
    request: Request,
    response: Response,
    services: ServicesDep,
    principal: Annotated[Principal, Depends(org_principal)],
) -> None:
    rule = READS if request.method in {"GET", "HEAD", "OPTIONS"} else WRITES
    state = await enforce(services.redis, rule, f"{principal.org_id}:{principal.sub}")
    for key, value in state.headers().items():
        response.headers.setdefault(key, value)


async def idempotent(request: Request, key: IdempotencyKey) -> None:
    # requires() authorizes the current request before reading any stored response.
    request.state.receipt_key = key


Idem = Depends(idempotent)
Limited = Depends(seat_limits)

TalentRead = Annotated[Ctx, Depends(requires("ahanroba.talent:read"))]
TalentWrite = Annotated[Ctx, Depends(requires("ahanroba.talent:write", Action.EDIT_RECORDS))]
ImportsWrite = Annotated[Ctx, Depends(requires("ahanroba.imports:write", Action.IMPORT))]
SearchRead = Annotated[Ctx, Depends(requires("ahanroba.search:read", Action.VIEW_RECORDS))]
NetworkWrite = Annotated[Ctx, Depends(requires("ahanroba.network:write", Action.NETWORK))]
PoolsRead = Annotated[Ctx, Depends(requires("ahanroba.pools:read"))]
PoolsWrite = Annotated[Ctx, Depends(requires("ahanroba.pools:write", Action.EDIT_RECORDS))]
CampaignsRead = Annotated[Ctx, Depends(requires("ahanroba.campaigns:read", Action.CAMPAIGNS))]
CampaignsWrite = Annotated[Ctx, Depends(requires("ahanroba.campaigns:write", Action.CAMPAIGNS))]
InboxRead = Annotated[Ctx, Depends(requires("ahanroba.inbox:read", Action.CAMPAIGNS))]
InboxWrite = Annotated[Ctx, Depends(requires("ahanroba.inbox:write", Action.CAMPAIGNS))]
MissionsRead = Annotated[Ctx, Depends(requires("ahanroba.missions:read", Action.MISSIONS))]
MissionsWrite = Annotated[Ctx, Depends(requires("ahanroba.missions:write", Action.MISSIONS))]
ComplianceRead = Annotated[
    Ctx, Depends(requires("ahanroba.compliance:read", Action.COMPLIANCE_READ))
]
ComplianceWrite = Annotated[
    Ctx, Depends(requires("ahanroba.compliance:write", Action.COMPLIANCE_WRITE))
]
ExportsWrite = Annotated[Ctx, Depends(requires("ahanroba.exports:write", Action.EXPORT))]
SettingsWrite = Annotated[Ctx, Depends(requires("ahanroba.settings:write", Action.SETTINGS))]
Member = Annotated[Ctx, Depends(requires("ahanroba.talent:read"))]
Reports = Annotated[Ctx, Depends(requires("ahanroba.talent:read", Action.REPORTS_AGGREGATE))]
