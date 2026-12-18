import asyncio
import time
from collections.abc import Awaitable, Callable
from typing import Any

import structlog
from sqlalchemy import select, union
from sqlalchemy.ext.asyncio import AsyncSession

from ahanroba_api.container import Services, build_services
from ahanroba_api.db import tenant_session
from ahanroba_api.models import (
    Campaign,
    ExportJob,
    NetworkContactRequest,
    NetworkView,
    OrgSettingsRow,
    Sender,
    SourcingMission,
    TalentRecord,
    Task,
)
from ahanroba_api.settings import get_settings
from ahanroba_common.spare import shared
from ahanroba_common.telemetry import setup_telemetry

log = structlog.get_logger()
Job = Callable[[Services], Awaitable[dict[str, Any]]]
TenantJob = Callable[[Services, AsyncSession, str], Awaitable[dict[str, int]]]


async def tenants(services: Services) -> list[str]:
    query = union(
        select(TalentRecord.tenant_id).distinct(),
        select(Sender.tenant_id).distinct(),
        select(Campaign.tenant_id).distinct(),
        select(NetworkContactRequest.tenant_id).distinct(),
        select(NetworkView.tenant_id).distinct(),
        select(SourcingMission.tenant_id).distinct(),
        select(Task.tenant_id).distinct(),
        select(ExportJob.tenant_id).distinct(),
        select(OrgSettingsRow.tenant_id).distinct(),
    )
    async with tenant_session(services.sessionmaker, None) as session:
        return sorted({row[0] for row in (await session.execute(query)).all()})


async def for_each_tenant(services: Services, fn: TenantJob) -> dict[str, Any]:
    totals: dict[str, int] = {}
    failed: list[str] = []
    ids = await tenants(services)
    for tenant_id in ids:
        try:
            async with tenant_session(services.sessionmaker, tenant_id) as session:
                result = await fn(services, session, tenant_id)
        except Exception:
            log.exception("job_tenant_failed", tenant_id=tenant_id)
            failed.append(tenant_id)
            continue
        for key, value in result.items():
            totals[key] = totals.get(key, 0) + value
    return {"tenants": len(ids), "failed": len(failed), **totals}


async def execute(
    services: Services, name: str, job: Job, lock_s: int = 3300
) -> dict[str, Any] | None:
    lock = f"job-lock:{name}"
    if not await shared(services.redis).set(lock, str(time.time()), nx=True, ex=lock_s):
        log.info("job_skipped_locked", job=name)
        return None
    started = time.monotonic()
    try:
        result = await job(services)
    finally:
        await shared(services.redis).delete(lock)
    log.info("job_done", job=name, seconds=round(time.monotonic() - started, 2), **result)
    return result


def main(name: str, job: Job) -> None:
    settings = get_settings()
    setup_telemetry(None, f"ahanroba-api-job-{name}", settings.otel_endpoint)

    async def _run() -> None:
        services = build_services(settings)
        try:
            await execute(services, name, job)
        finally:
            await services.aclose()

    asyncio.run(_run())
