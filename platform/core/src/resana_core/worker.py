import asyncio
import contextlib
import signal
from collections.abc import Awaitable, Callable
from typing import Any

import structlog
from aiosmtpd.smtp import SMTP

from ahanroba_common.bus import KafkaBus
from ahanroba_common.telemetry import configure_logging
from resana_core.container import Services, build_services
from resana_core.outbox import relay
from resana_core.services import comms, network
from resana_core.services.inbound import SmtpHandler
from resana_core.settings import Settings, get_settings

log = structlog.get_logger()


async def _loop(
    name: str, interval: float, stop: asyncio.Event, fn: Callable[[], Awaitable[Any]]
) -> None:
    while not stop.is_set():
        try:
            await fn()
        except Exception:
            log.exception("worker_loop_failed", loop=name)
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(stop.wait(), timeout=interval)


async def run(
    settings: Settings, svc: Services | None = None, stop: asyncio.Event | None = None
) -> None:
    configure_logging()
    services = svc or await build_services(settings)
    stop = stop or asyncio.Event()
    bus = KafkaBus(settings.kafka_bootstrap)
    loop = asyncio.get_running_loop()
    handler = SmtpHandler(services)
    server = await loop.create_server(
        lambda: SMTP(
            handler,
            hostname=settings.inbound_domain,
            data_size_limit=25 * 1024 * 1024,
            enable_SMTPUTF8=True,
        ),
        host=settings.inbound_host,
        port=settings.inbound_port,
    )
    log.info("inbound_smtp_listening", port=settings.inbound_port)

    async def flush() -> None:
        while await relay(services.sessionmaker, bus):
            continue

    async def schedule() -> None:
        while await comms.tick(services):
            continue

    async def expire() -> None:
        async with services.sessionmaker() as session, session.begin():
            await network.expire_requests(session)

    async def warm() -> None:
        with contextlib.suppress(Exception):
            await services.embedder.warm()

    tasks = [
        asyncio.create_task(_loop("outbox", settings.outbox_interval_s, stop, flush)),
        asyncio.create_task(_loop("sequences", settings.scheduler_interval_s, stop, schedule)),
        asyncio.create_task(_loop("expiry", 3600, stop, expire)),
        asyncio.create_task(warm()),
    ]
    for sig in (signal.SIGINT, signal.SIGTERM):
        with contextlib.suppress(NotImplementedError, RuntimeError):
            loop.add_signal_handler(sig, stop.set)
    try:
        await stop.wait()
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        server.close()
        await server.wait_closed()
        await bus.close()
        if svc is None:
            await services.aclose()


def main() -> None:
    asyncio.run(run(get_settings()))
