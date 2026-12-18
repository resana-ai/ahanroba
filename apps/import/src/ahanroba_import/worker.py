import asyncio
import signal

import structlog

from ahanroba_common.bus import run_consumer
from ahanroba_common.events import CloudEvent, Topics
from ahanroba_common.metrics import serve_metrics
from ahanroba_common.telemetry import setup_telemetry
from ahanroba_import.container import Services, build_services
from ahanroba_import.pipeline import Pipeline
from ahanroba_import.settings import Settings, get_settings

log = structlog.get_logger()


async def handle(services: Services, topic: str, event: CloudEvent) -> None:
    data = event.data
    tenant = str(data.get("tenant_id") or event.tenantid or "")
    batch_id = str(data.get("batch_id") or "")
    if not tenant or not batch_id:
        log.warning("import_event_incomplete", id=event.id, type=event.type)
        return
    await Pipeline(services).handle(event.type, tenant, batch_id)


async def run(settings: Settings, stop: asyncio.Event) -> None:
    services = build_services(settings)
    try:

        async def handler(topic: str, event: CloudEvent) -> None:
            await handle(services, topic, event)

        await run_consumer(
            settings.kafka_bootstrap, (Topics.INT_IMPORTS,), settings.consumer_group, handler, stop
        )
    finally:
        await services.aclose()


def main() -> None:
    settings = get_settings()
    setup_telemetry(None, "ahanroba-import", settings.otel_endpoint)
    serve_metrics(settings.metrics_port)

    async def _main() -> None:
        stop = asyncio.Event()
        loop = asyncio.get_running_loop()
        for sig in (signal.SIGTERM, signal.SIGINT):
            loop.add_signal_handler(sig, stop.set)
        await run(settings, stop)

    asyncio.run(_main())
