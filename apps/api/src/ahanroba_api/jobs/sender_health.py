from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ahanroba_api.campaigns.senders import evaluate
from ahanroba_api.container import Services
from ahanroba_api.domain.enums import SenderHealth
from ahanroba_api.jobs.runner import for_each_tenant
from ahanroba_api.jobs.runner import main as run_job
from ahanroba_api.models import Sender


async def evaluate_tenant(
    services: Services, session: AsyncSession, tenant_id: str
) -> dict[str, int]:
    senders = (await session.scalars(select(Sender))).all()
    suspended = 0
    for sender in senders:
        before = sender.health
        after = await evaluate(services, session, tenant_id, sender, act=True)
        if after == SenderHealth.SUSPENDED and before != SenderHealth.SUSPENDED:
            suspended += 1
    return {"senders": len(senders), "suspended": suspended}


async def run(services: Services) -> dict[str, Any]:
    return await for_each_tenant(services, evaluate_tenant)


def main() -> None:
    run_job("sender_health", run)


if __name__ == "__main__":
    main()
