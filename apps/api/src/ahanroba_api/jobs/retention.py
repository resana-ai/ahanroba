from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from ahanroba_api.container import Services
from ahanroba_api.jobs.runner import for_each_tenant
from ahanroba_api.jobs.runner import main as run_job
from ahanroba_api.services.compliance import retention_sweep


async def sweep_tenant(services: Services, session: AsyncSession, tenant_id: str) -> dict[str, int]:
    return await retention_sweep(services, session, tenant_id)


async def run(services: Services) -> dict[str, Any]:
    return await for_each_tenant(services, sweep_tenant)


def main() -> None:
    run_job("retention", run)


if __name__ == "__main__":
    main()
