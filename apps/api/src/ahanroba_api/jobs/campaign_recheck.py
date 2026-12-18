from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from ahanroba_api.campaigns.lifecycle import recheck_due
from ahanroba_api.container import Services
from ahanroba_api.jobs.runner import for_each_tenant
from ahanroba_api.jobs.runner import main as run_job


async def recheck_tenant(
    services: Services, session: AsyncSession, tenant_id: str
) -> dict[str, int]:
    return {"stopped": await recheck_due(services, session, tenant_id)}


async def run(services: Services) -> dict[str, Any]:
    return await for_each_tenant(services, recheck_tenant)


def main() -> None:
    run_job("campaign_recheck", run)


if __name__ == "__main__":
    main()
