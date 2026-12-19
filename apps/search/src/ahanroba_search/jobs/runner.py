import asyncio
from collections.abc import Awaitable, Callable
from typing import Any

import structlog

from ahanroba_common.spare import shared
from ahanroba_common.telemetry import setup_telemetry
from ahanroba_search.container import Services, build_services
from ahanroba_search.settings import get_settings

log = structlog.get_logger()


def main(name: str, job: Callable[[Services], Awaitable[dict[str, Any]]]) -> None:
    settings = get_settings()
    setup_telemetry(None, f"ahanroba-search-job-{name}", settings.otel_endpoint)

    async def _run() -> None:
        services = build_services(settings)
        try:
            if not await shared(services.redis).set(
                f"job-lock:search:{name}", "1", nx=True, ex=3300
            ):
                log.info("job_skipped_locked", job=name)
                return
            try:
                log.info("job_done", job=name, **await job(services))
            finally:
                await shared(services.redis).delete(f"job-lock:search:{name}")
        finally:
            await services.aclose()

    asyncio.run(_run())
