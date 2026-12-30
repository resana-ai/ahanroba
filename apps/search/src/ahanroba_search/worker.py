import asyncio
import contextlib
import signal
from functools import partial

import structlog
from opensearchpy.exceptions import ConnectionError as OpenSearchConnectionError
from qdrant_client.http.exceptions import ResponseHandlingException

from ahanroba_common.bus import run_consumer
from ahanroba_common.events import CloudEvent, Topics
from ahanroba_common.metrics import serve_metrics
from ahanroba_common.telemetry import setup_telemetry
from ahanroba_search import indexer
from ahanroba_search.container import Services, build_services
from ahanroba_search.settings import Settings, get_settings

log = structlog.get_logger()
TOPICS = (Topics.TALENT, Topics.INT_INDEX)


async def consume(services: Services, stop: asyncio.Event) -> None:
    settings = services.settings

    async def handler(topic: str, event: CloudEvent) -> None:
        try:
            await indexer.handle(services, topic, event)
        except (OpenSearchConnectionError, ResponseHandlingException) as exc:
            # the search engines are away: the event waits, it is not at fault
            raise ConnectionError("the index is not reachable") from exc

    await run_consumer(
        settings.kafka_bootstrap,
        TOPICS,
        settings.consumer_group,
        handler,
        stop,
        batch_handler=partial(indexer.handle_upserts, services),
        # The first imported record may create its topic long after the worker starts.
        metadata_max_age_ms=10_000,
    )


async def run(settings: Settings, stop: asyncio.Event) -> None:
    services = build_services(settings)
    try:
        await consume(services, stop)
    finally:
        await services.aclose()


def main() -> None:
    settings = get_settings()
    setup_telemetry(None, "ahanroba-search-worker", settings.otel_endpoint)
    serve_metrics(settings.metrics_port)

    async def _main() -> None:
        stop = asyncio.Event()
        loop = asyncio.get_running_loop()
        for sig in (signal.SIGTERM, signal.SIGINT):
            loop.add_signal_handler(sig, stop.set)
        with contextlib.suppress(asyncio.CancelledError):
            await run(settings, stop)

    asyncio.run(_main())
