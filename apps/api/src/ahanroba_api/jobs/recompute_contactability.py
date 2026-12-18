from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ahanroba_api.container import Services
from ahanroba_api.domain.enums import ContactState
from ahanroba_api.jobs.runner import for_each_tenant
from ahanroba_api.jobs.runner import main as run_job
from ahanroba_api.models import TalentRecord
from ahanroba_api.services import contactability as cty

BATCH = 1000


async def recompute_tenant(
    services: Services, session: AsyncSession, tenant_id: str
) -> dict[str, int]:
    ids = list(
        (
            await session.scalars(
                select(TalentRecord.id)
                .where(TalentRecord.merged_into.is_(None))
                .order_by(TalentRecord.id)
            )
        ).all()
    )
    stale = 0
    for start in range(0, len(ids), BATCH):
        verdicts = await cty.recompute(session, tenant_id, ids[start : start + BATCH])
        stale += sum(
            1
            for by_channel in verdicts.values()
            for v in by_channel.values()
            if v.state == ContactState.RE_PERMISSION_ONLY
        )
    return {"records": len(ids), "re_permission_only": stale}


async def run(services: Services) -> dict[str, Any]:
    return await for_each_tenant(services, recompute_tenant)


def main() -> None:
    run_job("recompute_contactability", run)


if __name__ == "__main__":
    main()
