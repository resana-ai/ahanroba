from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from ahanroba_api.container import Services
from ahanroba_api.jobs.runner import for_each_tenant
from ahanroba_api.jobs.runner import main as run_job
from ahanroba_api.services.compliance import re_permission_candidates
from ahanroba_api.services.core import admin_ids, notify


async def suggest_tenant(
    services: Services, session: AsyncSession, tenant_id: str
) -> dict[str, int]:
    ids = await re_permission_candidates(session)
    if ids:
        notify(
            session,
            tenant_id,
            await admin_ids(services, tenant_id),
            "re_permission_suggested",
            params={"count": len(ids)},
            link="/compliance?tab=retention",
        )
    return {"candidates": len(ids)}


async def run(services: Services) -> dict[str, Any]:
    return await for_each_tenant(services, suggest_tenant)


def main() -> None:
    run_job("re_permission_suggest", run)


if __name__ == "__main__":
    main()
