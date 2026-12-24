from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from resana_core.models import Membership, Org, Plan, UsageRecord

SEAT_ROLES = ("owner", "admin", "recruiter")
UNITS = {
    "ahanroba:network_views_per_month": "ahanroba.network_view",
    "ahanroba:missions_per_month": "ahanroba.mission",
}


def month_start() -> datetime:
    now = datetime.now(UTC)
    return datetime(now.year, now.month, 1, tzinfo=UTC)


async def entitlements(session: AsyncSession, org: Org) -> dict[str, Any]:
    plan = await session.get(Plan, org.plan_id)
    values = {**(plan.entitlements if plan else {}), **(org.entitlement_overrides or {})}
    seats = int(
        await session.scalar(
            select(func.count())
            .select_from(Membership)
            .where(Membership.org_id == org.id, Membership.role.in_(SEAT_ROLES))
        )
        or 0
    )
    return {"org_id": org.id, "plan": org.plan_id, "seats": seats, "entitlements": values}


async def usage(session: AsyncSession, org_id: str) -> dict[str, int]:
    rows = (
        await session.execute(
            select(UsageRecord.unit, func.coalesce(func.sum(UsageRecord.quantity), 0))
            .where(UsageRecord.org_id == org_id, UsageRecord.at >= month_start())
            .group_by(UsageRecord.unit)
        )
    ).all()
    return {str(unit): int(total) for unit, total in rows}
