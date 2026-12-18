from datetime import timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ahanroba_api.container import Services
from ahanroba_api.domain.enums import SenderHealth, SenderType
from ahanroba_api.jobs.runner import for_each_tenant
from ahanroba_api.jobs.runner import main as run_job
from ahanroba_api.models import Sender
from ahanroba_api.services.core import now

MAX_STAGE = 3
STAGE_DAYS = 7


async def warm_tenant(services: Services, session: AsyncSession, tenant_id: str) -> dict[str, int]:
    senders = (
        await session.scalars(
            select(Sender).where(
                Sender.type == SenderType.MAILBOX,
                Sender.health == SenderHealth.OK,
                Sender.warmup_stage < MAX_STAGE,
            )
        )
    ).all()
    advanced = 0
    for sender in senders:
        if sender.created_at <= now() - timedelta(days=STAGE_DAYS * (sender.warmup_stage + 1)):
            sender.warmup_stage += 1
            sender.bump()
            advanced += 1
    return {"advanced": advanced}


async def run(services: Services) -> dict[str, Any]:
    return await for_each_tenant(services, warm_tenant)


def main() -> None:
    run_job("sender_warmup", run)


if __name__ == "__main__":
    main()
