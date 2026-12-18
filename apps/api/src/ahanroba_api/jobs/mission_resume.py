from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ahanroba_api.container import Services
from ahanroba_api.jobs.runner import for_each_tenant
from ahanroba_api.jobs.runner import main as run_job
from ahanroba_api.models import SourcingMission
from ahanroba_api.services.core import emit
from ahanroba_api.services.mission_recovery import ready_for_retry
from ahanroba_common.events import Topics


async def resume_tenant(
    services: Services, session: AsyncSession, tenant_id: str
) -> dict[str, int]:
    queued = 0
    stmt = (
        select(SourcingMission.id, SourcingMission.status_reason, SourcingMission.version)
        .where(
            SourcingMission.tenant_id == tenant_id,
            ready_for_retry(),
        )
        .order_by(SourcingMission.id)
        .limit(500)
    )
    cursor = ""
    while True:
        page = stmt.where(SourcingMission.id > cursor) if cursor else stmt
        rows = (await session.execute(page)).all()
        for mission_id, reason, version in rows:
            emit(
                session,
                "ahanroba.mission.resume",
                {
                    "mission_id": mission_id,
                    "tenant_id": tenant_id,
                    "reason": reason,
                    "version": version,
                },
                tenant_id=tenant_id,
                key=mission_id,
                topic=Topics.INT_MISSIONS,
            )
        queued += len(rows)
        if len(rows) < 500:
            return {"queued": queued, "resumed": queued}
        cursor = rows[-1][0]
        await session.flush()


async def run(services: Services) -> dict[str, Any]:
    return await for_each_tenant(services, resume_tenant)


def main() -> None:
    run_job("mission_resume", run)


if __name__ == "__main__":
    main()
