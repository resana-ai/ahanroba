import asyncio
from datetime import UTC, datetime, timedelta
from typing import Any

import structlog

from ahanroba_common.telemetry import setup_telemetry
from ahanroba_import.container import Services, build_services
from ahanroba_import.settings import get_settings

log = structlog.get_logger()


async def run(services: Services, now: datetime | None = None) -> dict[str, Any]:
    current = now or datetime.now(UTC)
    cutoff = current - timedelta(days=services.settings.raw_retention_days)
    stale = [k for k in await services.storage.older_than("tenants/", cutoff) if "/imports/" in k]
    deleted = await services.storage.delete(stale)
    aborted = await services.storage.abort_stale_uploads("tenants/", current - timedelta(days=1))
    return {"raw_deleted": deleted, "uploads_aborted": aborted}


def main() -> None:
    settings = get_settings()
    setup_telemetry(None, "ahanroba-import-job-cleanup", settings.otel_endpoint)

    async def _run() -> None:
        services = build_services(settings)
        try:
            log.info("job_done", job="cleanup", **await run(services))
        finally:
            await services.aclose()

    asyncio.run(_run())


if __name__ == "__main__":
    main()
