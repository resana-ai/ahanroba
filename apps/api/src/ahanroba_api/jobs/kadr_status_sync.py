from typing import Any

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from ahanroba_api.container import Services
from ahanroba_api.jobs.runner import for_each_tenant
from ahanroba_api.jobs.runner import main as run_job
from ahanroba_api.services import kadr
from ahanroba_api.services.core import now, org_settings
from ahanroba_common.errors import Problem


async def sync_tenant(
    services: Services,
    session: AsyncSession,
    tenant_id: str,
    http: httpx.AsyncClient | None = None,
) -> dict[str, int]:
    org, _ = await org_settings(session, tenant_id)
    try:
        target = kadr.link(services.settings, org, tenant_id)
    except Problem:
        return {"checked": 0, "changed": 0}
    records = await kadr.due(session, now())
    if not records:
        return {"checked": 0, "changed": 0}
    changed = await kadr.refresh(session, tenant_id, org, kadr.KadrClient(target, http), records)
    return {"checked": len(records), "changed": changed}


async def run(services: Services) -> dict[str, Any]:
    return await for_each_tenant(services, sync_tenant)


def main() -> None:
    run_job("kadr_status_sync", run)


if __name__ == "__main__":
    main()
