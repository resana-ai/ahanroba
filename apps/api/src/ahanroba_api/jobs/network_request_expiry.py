from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from ahanroba_api.container import Services
from ahanroba_api.domain.enums import RequestStatus
from ahanroba_api.jobs.runner import for_each_tenant
from ahanroba_api.jobs.runner import main as run_job
from ahanroba_api.models import NetworkContactRequest
from ahanroba_api.services.core import now
from ahanroba_api.services.network import REQUEST_TTL


async def expire_tenant(
    services: Services, session: AsyncSession, tenant_id: str
) -> dict[str, int]:
    current = now()
    rows = (
        await session.scalars(
            select(NetworkContactRequest).where(
                NetworkContactRequest.status == RequestStatus.PENDING,
                or_(
                    NetworkContactRequest.expires_at <= current,
                    NetworkContactRequest.created_at <= current - REQUEST_TTL,
                ),
            )
        )
    ).all()
    for req in rows:
        req.status = str(RequestStatus.EXPIRED)
        req.decided_at = current
    return {"expired": len(rows)}


async def run(services: Services) -> dict[str, Any]:
    return await for_each_tenant(services, expire_tenant)


def main() -> None:
    run_job("network_request_expiry", run)


if __name__ == "__main__":
    main()
