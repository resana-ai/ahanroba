from datetime import datetime, timedelta
from typing import Any

import structlog
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ahanroba_api.container import Services
from ahanroba_api.jobs.runner import for_each_tenant
from ahanroba_api.jobs.runner import main as run_job
from ahanroba_api.models import NetworkView, OutboundMessage, SourcingMission
from ahanroba_api.services.core import now
from ahanroba_common.platform import CoreError, CoreUnavailable

log = structlog.get_logger()


def window(at: datetime | None = None) -> tuple[datetime, datetime]:
    end = (at or now()).replace(minute=0, second=0, microsecond=0)
    return end - timedelta(hours=1), end


async def usage_for(session: AsyncSession, start: datetime, end: datetime) -> dict[str, int]:
    views = await session.scalar(
        select(func.count())
        .select_from(NetworkView)
        .where(
            NetworkView.charged.is_(True),
            NetworkView.viewed_at >= start,
            NetworkView.viewed_at < end,
        )
    )
    sms = await session.scalar(
        select(func.count())
        .select_from(OutboundMessage)
        .where(
            OutboundMessage.channel == "sms",
            OutboundMessage.status != "failed",
            OutboundMessage.at >= start,
            OutboundMessage.at < end,
        )
    )
    missions = await session.scalar(
        select(func.count())
        .select_from(SourcingMission)
        .where(SourcingMission.created_at >= start, SourcingMission.created_at < end)
    )
    ai_cost = await session.scalar(
        select(func.coalesce(func.sum(SourcingMission.ai_cost), 0)).where(
            SourcingMission.completed_at >= start, SourcingMission.completed_at < end
        )
    )
    return {
        "network_view": int(views or 0),
        "sms": int(sms or 0),
        "mission": int(missions or 0),
        "ai_cost": int(ai_cost or 0),
    }


async def report_tenant(
    services: Services, session: AsyncSession, tenant_id: str
) -> dict[str, int]:
    start, end = window()
    usage = await usage_for(session, start, end)
    reported = 0
    for unit, quantity in usage.items():
        if quantity <= 0:
            continue
        try:
            await services.platform.report_usage(
                tenant_id, unit, quantity, f"ahanroba:{tenant_id}:{unit}:{start:%Y%m%d%H}"
            )
            reported += 1
        except CoreError, CoreUnavailable:
            log.warning("usage_report_failed", tenant_id=tenant_id, unit=unit)
    return {"reported": reported}


async def run(services: Services) -> dict[str, Any]:
    return await for_each_tenant(services, report_tenant)


def main() -> None:
    run_job("usage_report", run)


if __name__ == "__main__":
    main()
