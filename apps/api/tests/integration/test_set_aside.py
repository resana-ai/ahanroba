"""What the receiver refuses for good is kept with a mark, found, counted and sent again; what is
about a person's erased or exported data stays open until it is done."""

import asyncio
import json
from functools import partial
from typing import Any

import asyncpg
import httpx
import pytest
from aiokafka.errors import MessageSizeTooLargeError
from alembic import command
from fastapi import FastAPI
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from ahanroba_api.events import consumers
from ahanroba_api.events.outbox import (
    ANSWERS,
    again_once,
    answers_once,
    keep,
    outbox_state,
    relay_once,
)
from ahanroba_api.migrate import config
from ahanroba_api.models import OutboxEvent
from ahanroba_common.bus import dispatch
from ahanroba_common.delivery import core_says
from ahanroba_common.events import CloudEvent
from ahanroba_common.health import health_router
from ahanroba_common.internal import ApiUnavailable

from .test_relay import Bus, Core, named, services, store

pytestmark = [pytest.mark.integration, pytest.mark.anyio]
type Sessions = async_sessionmaker[AsyncSession]
AGAIN = "UPDATE outbox SET refused = NULL, published_at = NULL WHERE key = :key"


async def marks(sessions: Sessions) -> dict[str, tuple[str | None, bool]]:
    """What the operator sees: the mark of each row, and whether it is still open."""
    async with sessions() as session:
        rows = (await session.scalars(select(OutboxEvent))).all()
        return {row.key: (row.refused, row.published_at is None) for row in rows}


async def run(sessions: Sessions, statement: str, **values: Any) -> None:
    async with sessions() as session, session.begin():
        await session.execute(text(statement), values)


async def number(service: Any, name: str) -> float:
    app = FastAPI()
    app.include_router(health_router({}, None, partial(outbox_state, service)))
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as http:
        page = (await http.get("/metrics")).text
    return float(page.split(f"\n{name} ")[1].split()[0])


def about(kind: str, subject: str, **data: Any) -> CloudEvent:
    return named(subject).model_copy(update={"type": kind, "data": data})


async def test_what_is_set_aside_is_found_counted_and_sent_again(sessions: Sessions) -> None:
    bus = Bus()
    service = services(sessions, bus, Core())
    await store(sessions, ("ahanroba.thing", "b", named("huge").to_bytes()))
    bus.wrong = {"huge": MessageSizeTooLargeError("over")}
    assert await relay_once(service) == 1
    assert await marks(sessions) == {"b": ("entry", False)}
    assert await number(service, 'ahanroba_outbox_refused{kind="entry"}') == 1
    assert await number(service, 'ahanroba_outbox_refused{kind="deletion"}') == 0
    assert await number(service, "ahanroba_outbox_oldest_waiting_seconds") == 0

    bus.wrong = {}
    await run(sessions, AGAIN, key="b")
    await run(sessions, "UPDATE outbox SET created_at = now() - interval '1 hour'")
    assert await number(service, "ahanroba_outbox_oldest_waiting_seconds") > 3500
    assert await relay_once(service) == 1
    assert bus.sent == ["huge"]
    assert await marks(sessions) == {"b": (None, False)}


async def test_an_answer_about_a_persons_data_stays_open_until_core_takes_it(
    sessions: Sessions,
) -> None:
    core = Core()
    service = services(sessions, Bus(), core)
    await store(sessions, (ANSWERS, "dsr_1", json.dumps({"status": "completed"}).encode()))
    core.status = {"dsr_1": 403}
    for _ in range(2):
        assert not await answers_once(service)
        assert await marks(sessions) == {"dsr_1": ("deletion", True)}
    assert await number(service, 'ahanroba_outbox_refused{kind="deletion"}') == 1
    core.status = {}
    assert await answers_once(service)
    assert core.taken == ["dsr_1"]
    assert await marks(sessions) == {"dsr_1": (None, False)}


async def test_an_event_that_cannot_be_handled_is_kept_and_a_deletion_stays_open(
    sessions: Sessions, monkeypatch: pytest.MonkeyPatch
) -> None:
    bus, stop, done = Bus(), asyncio.Event(), list[tuple[str, str]]()
    service = services(sessions, bus, Core())
    await store(sessions)
    broken = True

    async def receive(_: Any, topic: str, event: CloudEvent) -> None:
        if broken:
            raise RuntimeError("a fault of our own")
        done.append((topic, str(event.subject)))

    monkeypatch.setattr(consumers, "receive", receive)
    for topic, kind, subject in (
        ("core.dsr", "core.dsr.requested", "dsr_1"),
        ("core.job", "core.job.closed", "job_1"),
    ):
        event = about(kind, subject)
        for _ in range(2):  # read twice, it is still one row
            assert await dispatch(
                "g",
                topic,
                event,
                partial(receive, None),
                stop,
                delay=0.001,
                keep=partial(keep, service),
            )
    left = {"dsr_1": ("deletion", True), "job_1": ("entry", False)}
    assert await marks(sessions) == left
    assert await relay_once(service) == 0  # never on the bus
    assert not await again_once(service)
    assert (await marks(sessions), bus.sent) == (left, [])

    broken = False
    assert await again_once(service)
    await run(sessions, AGAIN, key="job_1")
    assert await again_once(service)
    assert await again_once(service)
    assert done == [("core.dsr", "dsr_1"), ("core.job", "job_1")]
    assert await marks(sessions) == {"dsr_1": (None, False), "job_1": (None, False)}


async def test_what_the_search_worker_could_not_delete_goes_back_until_a_person_saw_it(
    sessions: Sessions,
) -> None:
    bus = Bus()
    service = services(sessions, bus, Core())
    await store(sessions)
    gone = about("ahanroba.index.requested", "tal_1", op="delete", talent_ids=["tal_1"])
    assert await keep(service, "ahanroba-int.index.dlq", gone.to_bytes()) == "deletion"
    assert await relay_once(service) == 0
    assert not await again_once(service)
    assert bus.sent == ["tal_1"]
    assert await marks(sessions) == {"tal_1": ("deletion", False)}  # it rings on
    assert await again_once(service)
    assert bus.sent == ["tal_1"]
    await keep(service, "ahanroba-int.index.dlq", gone.to_bytes())  # it failed there again
    assert not await again_once(service)
    assert bus.sent == ["tal_1", "tal_1"]


def test_an_api_that_is_away_is_not_a_fault_of_the_event() -> None:
    assert core_says(ApiUnavailable("no answer")) == "away"
    assert core_says(ApiUnavailable("restarting", 503)) == "away"
    assert core_says(ApiUnavailable("its own error", 500)) == "record"


async def test_rows_that_waited_in_the_version_before_are_sent_once(
    database: str, sessions: Sessions
) -> None:
    import os

    admin = os.environ.get("AHANROBA_TEST_PG_ADMIN")
    if not admin:
        pytest.skip("needs the owner of the test database: AHANROBA_TEST_PG_ADMIN")
    owner = f"{admin.rsplit('/', 1)[0]}/{database.rsplit('/', 1)[1]}"
    bus = Bus()
    service = services(sessions, bus, Core())

    async def move(step: Any, target: str) -> None:
        cfg = config()
        cfg.set_main_option(
            "sqlalchemy.url", owner.replace("postgresql://", "postgresql+asyncpg://")
        )
        await asyncio.to_thread(step, cfg, target)

    async def add(name: str, topic: str) -> None:
        await connection.execute(
            "INSERT INTO outbox (id, topic, key, type, payload, attempts) "
            "VALUES ($1, $2, $1, $2, $3, 0)",
            f"evt_{name}",
            topic,
            named(name).to_bytes(),
        )

    await store(sessions)
    connection = await asyncpg.connect(owner)
    try:
        await move(command.downgrade, "0012")
        await add("a", "ahanroba.thing")
        await add("b", "ahanroba.thing")
        await move(command.upgrade, "head")
        assert await relay_once(service) == 2
        assert await relay_once(service) == 0
        await add("c", "incoming")
        await move(command.downgrade, "0012")
        await move(command.upgrade, "head")
        assert await relay_once(service) == 0
        assert await again_once(service)
        assert await connection.fetchval("SELECT count(*) FROM outbox") == 3
    finally:
        await move(command.upgrade, "head")
        await connection.execute("DELETE FROM outbox")
        await connection.close()
    assert bus.sent == ["a", "b"]
