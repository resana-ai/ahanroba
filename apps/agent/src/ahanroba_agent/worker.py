import asyncio
import signal

import structlog
from sqlalchemy import delete
from sqlalchemy.dialects.postgresql import insert

from ahanroba_agent.container import Services, build_services
from ahanroba_agent.db import ProcessedEvent
from ahanroba_agent.playbook import Playbook
from ahanroba_agent.settings import Settings, get_settings
from ahanroba_common.bus import run_consumer
from ahanroba_common.events import CloudEvent, Topics
from ahanroba_common.internal import ApiRejected
from ahanroba_common.metrics import serve_metrics
from ahanroba_common.telemetry import setup_telemetry

log = structlog.get_logger()
CONSUMER = "ahanroba-agent"


async def claim(services: Services, event: CloudEvent) -> bool:
    async with services.sessionmaker() as session, session.begin():
        result = await session.execute(
            insert(ProcessedEvent)
            .values(consumer=CONSUMER, event_id=event.id)
            .on_conflict_do_nothing()
            .returning(ProcessedEvent.id)
        )
        return result.scalar() is not None


async def release(services: Services, event: CloudEvent) -> None:
    async with services.sessionmaker() as session, session.begin():
        await session.execute(
            delete(ProcessedEvent).where(
                ProcessedEvent.consumer == CONSUMER, ProcessedEvent.event_id == event.id
            )
        )


async def handle(services: Services, topic: str, event: CloudEvent) -> bool:
    data = event.data
    tenant = str(data.get("tenant_id") or event.tenantid or "")
    mission_id = str(data.get("mission_id") or "")
    if not tenant or not mission_id:
        return False
    if not await claim(services, event):
        return False
    playbook = Playbook(services)
    try:
        retry_version = data.get("retry_version")
        if "retry_version" in data and (type(retry_version) is not int or retry_version < 1):
            return False
        if event.type == "ahanroba.mission.plan":
            await playbook.plan(tenant, mission_id, retry_version=retry_version)
        elif event.type == "ahanroba.mission.run":
            await playbook.run(tenant, mission_id, retry_version=retry_version)
        elif event.type == "ahanroba.mission.resume":
            await playbook.resume(
                tenant, mission_id, version=data.get("version"), reason=data.get("reason")
            )
        elif event.type == "ahanroba.mission.cancel":
            await playbook.cancel(tenant, mission_id)
    except ApiRejected as exc:
        if exc.status in {404, 410}:
            log.warning("mission_gone", mission_id=mission_id, type=event.type, status=exc.status)
            return False
        await release(services, event)
        raise
    except Exception:
        await release(services, event)
        raise
    return True


async def run(settings: Settings, stop: asyncio.Event) -> None:
    services = build_services(settings)
    try:

        async def handler(topic: str, event: CloudEvent) -> None:
            await handle(services, topic, event)

        await run_consumer(
            settings.kafka_bootstrap, (Topics.INT_MISSIONS,), settings.consumer_group, handler, stop
        )
    finally:
        await services.aclose()


def main() -> None:
    settings = get_settings()
    setup_telemetry(None, "ahanroba-agent", settings.otel_endpoint)
    serve_metrics(settings.metrics_port)

    async def _main() -> None:
        stop = asyncio.Event()
        loop = asyncio.get_running_loop()
        for sig in (signal.SIGTERM, signal.SIGINT):
            loop.add_signal_handler(sig, stop.set)
        await run(settings, stop)

    asyncio.run(_main())
