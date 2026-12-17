import asyncio
import contextlib
import signal
import time
from functools import partial

import structlog

from ahanroba_api.container import Services, build_services
from ahanroba_api.events import consumers
from ahanroba_api.events.outbox import keep, relay_forever
from ahanroba_api.services import webhooks
from ahanroba_api.settings import Settings, get_settings
from ahanroba_common import ratelimit
from ahanroba_common.bus import DEAD, run_consumer
from ahanroba_common.events import CloudEvent, Topics
from ahanroba_common.metrics import serve_metrics
from ahanroba_common.spare import shared
from ahanroba_common.telemetry import setup_telemetry

log = structlog.get_logger()
TOPICS = (
    *Topics.CORE_ALL,
    Topics.INT_EXPORTS,
    Topics.INT_NOTIFICATIONS,
    *consumers.PUBLIC_TOPICS,
    # what the other workers could not handle: kept in the outbox like the rest
    f"{Topics.TALENT}{DEAD}",
    f"{Topics.INT_INDEX}{DEAD}",
    f"{Topics.INT_IMPORTS}{DEAD}",
    f"{Topics.INT_MISSIONS}{DEAD}",
)


async def scheduler(services: Services, stop: asyncio.Event, tick: float = 30.0) -> None:
    from ahanroba_api.jobs import JOBS
    from ahanroba_api.jobs.runner import execute

    while not stop.is_set():
        for name, schedule in JOBS.items():
            key = f"job-last:{name}"
            raw = await shared(services.redis).get(key)
            last = float(raw) if raw else 0.0
            if time.time() - last < schedule.interval_s:
                continue
            try:
                await execute(services, name, schedule.job)
            except Exception:
                log.exception("job_failed", job=name)
            await shared(services.redis).set(key, str(time.time()))
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(stop.wait(), timeout=tick)


async def run(
    settings: Settings, services: Services | None = None, stop: asyncio.Event | None = None
) -> None:
    owned = services is None
    svc = services or build_services(settings)
    stop = stop or asyncio.Event()
    tasks = [
        asyncio.create_task(relay_forever(svc, stop), name="outbox"),
        asyncio.create_task(webhooks.deliver_forever(svc, stop), name="webhooks"),
    ]

    async def handler(topic: str, event: CloudEvent) -> None:
        await consumers.receive(svc, topic, event)

    tasks.append(
        asyncio.create_task(
            run_consumer(
                settings.kafka_bootstrap,
                TOPICS,
                settings.consumer_group,
                handler,
                stop,
                keep=partial(keep, svc),
            ),
            name="consumer",
        )
    )
    if settings.dev_scheduler:
        tasks.append(asyncio.create_task(scheduler(svc, stop), name="scheduler"))
    log.info("worker_started", tasks=[t.get_name() for t in tasks])
    try:
        await stop.wait()
    finally:
        for task in tasks:
            with contextlib.suppress(Exception):
                await asyncio.wait_for(task, timeout=10)
        if owned:
            await svc.aclose()


def main() -> None:
    settings = get_settings()
    ratelimit.configure(settings.rate_limits)
    setup_telemetry(None, "ahanroba-api-worker", settings.otel_endpoint)
    serve_metrics(settings.metrics_port)

    async def _main() -> None:
        stop = asyncio.Event()
        loop = asyncio.get_running_loop()
        for sig in (signal.SIGTERM, signal.SIGINT):
            loop.add_signal_handler(sig, stop.set)
        await run(settings, stop=stop)

    asyncio.run(_main())
