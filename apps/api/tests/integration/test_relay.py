"""One row the receiver will never take must not hold up the others, and an outage loses nothing.
The relay meets the real errors of the Kafka client, and the answers go through the real client of
Core before a stand-in that answers as Core does."""

import asyncio
import json
from types import SimpleNamespace
from typing import Any

import httpx
import pytest
from aiokafka.errors import (
    KafkaConnectionError,
    KafkaTimeoutError,
    MessageSizeTooLargeError,
    PolicyViolationError,
)
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from ahanroba_api.events.outbox import ANSWERS, answers_once, relay_once
from ahanroba_api.models import OutboxEvent
from ahanroba_common.bus import ATTEMPTS, dispatch
from ahanroba_common.events import CloudEvent
from ahanroba_common.platform import PlatformClient

pytestmark = [pytest.mark.integration, pytest.mark.anyio]


def named(name: str) -> CloudEvent:
    return CloudEvent.model_validate(
        {
            "id": f"evt_{name}",
            "time": "2026-12-24T10:00:00Z",
            "source": "ahanroba",
            "type": "ahanroba.thing.made",
            "subject": name,
            "data": {},
        }
    )


class Bus:
    def __init__(self) -> None:
        self.sent: list[str] = []
        self.wrong: dict[str, Exception] = {}

    async def publish(self, topic: str, event: CloudEvent, key: str | None = None) -> None:
        wrong = self.wrong.get(str(event.subject)) or self.wrong.get("all")
        if wrong is not None:
            raise wrong
        self.sent.append(str(event.subject))


class Core:
    """The status for each call, by its last-but-one part; ``down`` counts for all of them."""

    def __init__(self) -> None:
        self.down: int | Exception | None = None
        self.sign_in: Exception | None = None
        self.status: dict[str, int] = {}
        self.taken: list[str] = []

    async def token(self) -> str:
        if self.sign_in is not None:
            raise self.sign_in
        return "t"

    def __call__(self, request: httpx.Request) -> httpx.Response:
        if isinstance(self.down, Exception):
            raise self.down
        name = request.url.path.split("/")[-2]
        status = self.down or self.status.get(name, 202)
        if status == 202:
            self.taken.append(name)
        return httpx.Response(status, json={})

    def client(self) -> PlatformClient:
        return PlatformClient("http://core/platform/v1", self, transport=httpx.MockTransport(self))


def services(sessions: async_sessionmaker[AsyncSession], bus: Bus, core: Core) -> Any:
    return SimpleNamespace(sessionmaker=sessions, bus=bus, platform=core.client())


async def store(sessions: async_sessionmaker[AsyncSession], *rows: tuple[str, str, bytes]) -> None:
    async with sessions() as session, session.begin():
        await session.execute(delete(OutboxEvent))
        for at, (topic, key, payload) in enumerate(rows):
            session.add(
                OutboxEvent(
                    id=f"evt_{at:03}", topic=topic, key=key, type="ahanroba.x.y", payload=payload
                )
            )


async def waiting(sessions: async_sessionmaker[AsyncSession]) -> list[str]:
    async with sessions() as session:
        query = select(OutboxEvent.key).where(OutboxEvent.published_at.is_(None))
        return list((await session.scalars(query.order_by(OutboxEvent.id))).all())


async def test_an_event_that_fails_alone_holds_up_only_its_own_record(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    bus = Bus()
    service = services(sessions, bus, Core())
    names = [("a1", "a"), ("huge", "b"), ("b2", "b"), ("c1", "c"), ("c2", "c"), ("d1", "d")]
    await store(sessions, *(("ahanroba.thing", key, named(name).to_bytes()) for name, key in names))
    bus.wrong = {"huge": MessageSizeTooLargeError("over"), "c1": PolicyViolationError()}
    while await relay_once(service, batch=2):  # the ones that wait do not fill the batch
        pass
    assert bus.sent == ["a1", "b2", "d1"]
    assert await waiting(sessions) == ["c", "c"]
    bus.wrong = {}
    assert await relay_once(service) == 2
    assert bus.sent == ["a1", "b2", "d1", "c1", "c2"]


async def test_nothing_is_lost_or_sent_twice_while_kafka_is_away(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    bus = Bus()
    service = services(sessions, bus, Core())
    names = ("a1", "a2", "b1")
    await store(sessions, *(("ahanroba.thing", n[0], named(n).to_bytes()) for n in names))
    bus.wrong = {"a2": KafkaTimeoutError()}
    assert await relay_once(service) == 1
    bus.wrong = {"all": KafkaConnectionError()}
    assert await relay_once(service) == 0
    assert await waiting(sessions) == ["a", "b"]
    bus.wrong = {}
    assert await relay_once(service) == 2
    assert bus.sent == ["a1", "a2", "b1"]


async def test_a_refused_answer_blocks_nobody_and_an_outage_loses_none(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    core = Core()
    service = services(sessions, Bus(), core)
    names = ["gone", "none", "odd", "failing", "good"]
    body = json.dumps({"status": "completed"}).encode()
    await store(sessions, *((ANSWERS, name, body) for name in names))
    for outage in (httpx.ReadTimeout("slow"), httpx.ConnectError("away"), 502, 503):
        core.down = outage
        assert not await answers_once(service)
        assert await waiting(sessions) == names
    core.down, core.sign_in = None, httpx.ConnectError("no token")
    assert not await answers_once(service)
    assert await waiting(sessions) == names

    core.sign_in = None
    core.status = {"gone": 403, "none": 404, "odd": 422, "failing": 500}
    while await answers_once(service, batch=1):
        pass
    # Privacy answers stay open for operator recovery on a permanent refusal.
    assert await waiting(sessions) == ["gone", "none", "odd", "failing"]
    async with sessions() as session:
        marked = select(OutboxEvent.key).where(OutboxEvent.refused == "deletion")
        assert set((await session.scalars(marked)).all()) == {"gone", "none", "odd"}
    assert core.taken == ["good"]
    core.status = {}
    assert await answers_once(service)
    assert core.taken == ["good", "gone", "none", "odd", "failing"]
    assert await waiting(sessions) == []


async def test_the_consumer_waits_for_core_and_sets_a_broken_event_aside() -> None:
    core, stop = Core(), asyncio.Event()
    platform = core.client()
    tries: list[str] = []

    async def handler(topic: str, event: CloudEvent) -> None:
        name = str(event.subject)
        tries.append(name)
        if len(tries) > 20:
            core.down = None
        await platform.dsr_result(name, {})

    core.status = {"broken": 422}
    assert await dispatch("g", "t", named("broken"), handler, stop, delay=0.01)
    assert tries == ["broken"] * ATTEMPTS
    core.down = 503
    assert await dispatch("g", "t", named("first"), handler, stop, delay=0.001)
    assert core.taken == ["first"]
    assert len(tries) > 2 * ATTEMPTS
    core.down = 503
    stop.set()
    assert not await dispatch("g", "t", named("second"), handler, stop)
