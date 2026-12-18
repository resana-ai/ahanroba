from datetime import timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ahanroba_api.container import Services
from ahanroba_api.jobs.runner import for_each_tenant
from ahanroba_api.jobs.runner import main as run_job
from ahanroba_api.models import ExportJob, NetworkView
from ahanroba_api.services.core import audit, notify, now, owner_ids

VIEW_THRESHOLD = 100
EXPORT_THRESHOLD = 3


async def _flag(
    services: Services,
    session: AsyncSession,
    tenant_id: str,
    user_id: str,
    kind: str,
    count: int,
) -> bool:
    key = f"anomaly:{tenant_id}:{user_id}:{kind}:{now():%Y%m%d%H}"
    if not await services.redis.set(key, "1", nx=True, ex=7200):
        return False
    notify(
        session,
        tenant_id,
        await owner_ids(services, tenant_id),
        f"anomaly_{kind}",
        params={"user": user_id, "count": count},
        link="/settings/team",
    )
    audit(session, tenant_id, None, f"anomaly.{kind}", user_id, count=count)
    return True


async def scan_tenant(services: Services, session: AsyncSession, tenant_id: str) -> dict[str, int]:
    since = now() - timedelta(hours=1)
    flagged = 0
    views = (
        await session.execute(
            select(NetworkView.user_id, func.count())
            .where(NetworkView.viewed_at >= since)
            .group_by(NetworkView.user_id)
            .having(func.count() >= VIEW_THRESHOLD)
        )
    ).all()
    for user_id, count in views:
        flagged += await _flag(
            services,
            session,
            tenant_id,
            user_id,
            "mass_network_view",
            int(count),
        )
    exports = (
        await session.execute(
            select(ExportJob.requested_by, func.count())
            .where(ExportJob.created_at >= since)
            .group_by(ExportJob.requested_by)
            .having(func.count() >= EXPORT_THRESHOLD)
        )
    ).all()
    for user_id, count in exports:
        flagged += await _flag(services, session, tenant_id, user_id, "mass_export", int(count))
    return {"flagged": flagged}


async def run(services: Services) -> dict[str, Any]:
    return await for_each_tenant(services, scan_tenant)


def main() -> None:
    run_job("anomalies", run)


if __name__ == "__main__":
    main()
