import asyncio
import contextlib
from collections.abc import Awaitable, Callable, Sequence
from typing import Any, Protocol

import structlog

from ahanroba_common.delivery import core_says
from ahanroba_common.events import CloudEvent
from ahanroba_common.metrics import EVENTS_HANDLED

log = structlog.get_logger()
Handler = Callable[[str, CloudEvent], Awaitable[None]]
BatchHandler = Callable[[str, Sequence[CloudEvent]], Awaitable[int]]
Keep = Callable[[str, bytes], Awaitable[object]]
ATTEMPTS = 5
DEAD = ".dlq"


class EventBus(Protocol):
    async def publish(self, topic: str, event: CloudEvent, key: str | None = None) -> None: ...

    async def close(self) -> None: ...


class KafkaBus:
    def __init__(self, bootstrap: str) -> None:
        self._bootstrap = bootstrap
        self._producer: Any = None
        self._lock = asyncio.Lock()

    async def _ensure(self) -> Any:
        async with self._lock:
            if self._producer is None:
                from aiokafka import AIOKafkaProducer

                producer = AIOKafkaProducer(
                    bootstrap_servers=self._bootstrap, acks="all", enable_idempotence=True
                )
                await producer.start()
                self._producer = producer
            return self._producer

    async def publish(self, topic: str, event: CloudEvent, key: str | None = None) -> None:
        producer = await self._ensure()
        await producer.send_and_wait(
            topic,
            key=(key or event.subject or event.id).encode(),
            value=event.to_bytes(),
            headers=[
                ("content-type", b"application/cloudevents+json"),
                ("ce_type", event.type.encode()),
            ],
        )

    async def pass_on(self, topic: str, payload: bytes) -> None:
        producer = await self._ensure()
        await producer.send_and_wait(f"{topic}{DEAD}", value=payload)

    async def close(self) -> None:
        if self._producer is not None:
            await self._producer.stop()
            self._producer = None


async def dispatch(
    group_id: str,
    topic: str,
    event: CloudEvent,
    handler: Handler,
    stop: asyncio.Event,
    delay: float = 0.5,
    keep: Keep | None = None,
) -> bool:
    """One event, until it is dealt with. While Core or the database is away it waits; after
    ``ATTEMPTS`` failures of its own it is given to ``keep``, so that it never holds up the others
    and a person finds it. ``False``: stopped before that."""
    failures = 0
    while not stop.is_set():
        try:
            await handler(topic, event)
        except Exception as exc:
            failures += core_says(exc) != "away"
            if failures >= ATTEMPTS:
                EVENTS_HANDLED.labels(group_id, topic, "set_aside").inc()
                log.exception("event_set_aside", topic=topic, type=event.type, id=event.id)
                return await _kept(keep, topic, event.to_bytes(), stop)
            EVENTS_HANDLED.labels(group_id, topic, "retry").inc()
            log.exception("event_handler_failed", type=event.type, id=event.id)
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(stop.wait(), timeout=delay)
            delay = min(delay * 2, 30)
        else:
            EVENTS_HANDLED.labels(group_id, topic, "ok").inc()
            return True
    return False


async def _kept(keep: Keep | None, topic: str, payload: bytes, stop: asyncio.Event) -> bool:
    """Nothing is read any further before the event is stored."""
    if keep is None:
        return True
    while not stop.is_set():
        try:
            await keep(topic, payload)
        except Exception as exc:
            log.warning("event_not_kept", topic=topic, error=type(exc).__name__)
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(stop.wait(), timeout=1)
        else:
            return True
    return False


async def _flush(
    group_id: str,
    topic: str,
    events: Sequence[CloudEvent],
    handler: Handler,
    stop: asyncio.Event,
    keep: Keep,
    batch_handler: BatchHandler | None,
) -> bool:
    """A batch may acknowledge an ordered prefix. Isolate failures via normal delivery."""
    position = 0
    while position < len(events):
        if stop.is_set():
            return False
        if batch_handler is not None and position + 1 < len(events):
            try:
                consumed = await batch_handler(topic, events[position:])
            except Exception as exc:
                log.warning("batch_retry_individually", topic=topic, error=type(exc).__name__)
                batch_handler = None
            else:
                if 0 < consumed <= len(events) - position:
                    EVENTS_HANDLED.labels(group_id, topic, "ok").inc(consumed)
                    position += consumed
                    continue
        if not await dispatch(group_id, topic, events[position], handler, stop, keep=keep):
            return False
        position += 1
    return True


async def run_consumer(
    bootstrap: str,
    topics: Sequence[str],
    group_id: str,
    handler: Handler,
    stop: asyncio.Event,
    keep: Keep | None = None,
    *,
    batch_handler: BatchHandler | None = None,
    metadata_max_age_ms: int = 300_000,
) -> None:
    """``keep`` stores an event that could not be handled where a person finds it. Without it the
    event goes to ``<topic>.dlq``, and the worker of the API keeps it (``events.outbox.keep``)."""
    dead = KafkaBus(bootstrap)
    try:
        await _consume(
            bootstrap,
            topics,
            group_id,
            handler,
            stop,
            keep or dead.pass_on,
            batch_handler,
            metadata_max_age_ms,
        )
    finally:
        with contextlib.suppress(Exception):
            await dead.close()


async def _consume(
    bootstrap: str,
    topics: Sequence[str],
    group_id: str,
    handler: Handler,
    stop: asyncio.Event,
    keep: Keep,
    batch_handler: BatchHandler | None = None,
    metadata_max_age_ms: int = 300_000,
) -> None:
    from aiokafka import AIOKafkaConsumer

    consumer = AIOKafkaConsumer(
        *topics,
        bootstrap_servers=bootstrap,
        group_id=group_id,
        enable_auto_commit=False,
        auto_offset_reset="earliest",
        metadata_max_age_ms=metadata_max_age_ms,
    )
    await consumer.start()
    log.info("consumer_started", group=group_id, topics=list(topics))
    try:
        while not stop.is_set():
            batch = await consumer.getmany(timeout_ms=500, max_records=100)
            for records in batch.values():
                pending: list[CloudEvent] = []
                for record in records:
                    try:
                        event = CloudEvent.from_bytes(record.value)
                    except TypeError, ValueError:
                        if not await _flush(
                            group_id, record.topic, pending, handler, stop, keep, batch_handler
                        ):
                            return
                        pending.clear()
                        EVENTS_HANDLED.labels(group_id, record.topic, "unparseable").inc()
                        log.error("event_unparseable", topic=record.topic, offset=record.offset)  # noqa: TRY400
                        if not await _kept(keep, record.topic, record.value or b"", stop):
                            return
                        continue
                    if record.topic.endswith(DEAD):
                        if not await _kept(keep, record.topic, record.value, stop):
                            return
                        continue
                    if batch_handler is not None:
                        pending.append(event)
                    elif not await dispatch(
                        group_id, record.topic, event, handler, stop, keep=keep
                    ):
                        return
                if pending and not await _flush(
                    group_id, records[0].topic, pending, handler, stop, keep, batch_handler
                ):
                    return
            if batch:
                await consumer.commit()
    finally:
        with contextlib.suppress(Exception):
            await consumer.stop()
