import asyncio
import hashlib
import json
import time
from collections.abc import Awaitable, Callable

import structlog
from sqlalchemy import Select, func, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from ahanroba_api.container import Services
from ahanroba_api.models import OutboxEvent
from ahanroba_api.services.core import now
from ahanroba_common.bus import DEAD
from ahanroba_common.delivery import Verdict, core_says, first_time, kafka_says, kind_of
from ahanroba_common.events import CloudEvent
from ahanroba_common.metrics import OUTBOX_PUBLISHED, OUTBOX_REFUSED, OUTBOX_WAITING

log = structlog.get_logger()
# answers to data requests wait in the outbox for Core's HTTP API; they never go on the bus
ANSWERS = "core-dsr-answers"
# an event of the bus that could not be handled is kept here too, and handled again from here;
# ``type`` holds the topic it came from
INCOMING = "incoming"
OWN = (ANSWERS, INCOMING)


async def deliver(
    session: AsyncSession,
    due: Select[OutboxEvent],
    send: Callable[[OutboxEvent], Awaitable[object]],
    says: Callable[[Exception], Verdict],
    batch: int,
    *,
    forget: bool = False,
) -> tuple[int, bool]:
    """Send the due events, oldest first. Returns how many are dealt with (sent or set aside), and
    whether nothing had to wait. A row set aside keeps its content and the mark ``refused``; one of
    ``OWN`` about a person's data is marked and stays open. ``forget``: once it is done, the copy of
    the person's data is not kept here."""
    dealt = 0
    topics: set[str] = set()
    keys: set[str] = set()
    while True:
        held = len(topics) + len(keys)
        rows = (
            await session.scalars(
                due.where(
                    OutboxEvent.published_at.is_(None),
                    OutboxEvent.topic.not_in(topics),
                    OutboxEvent.key.not_in(keys),
                )
                .order_by(OutboxEvent.created_at, OutboxEvent.id)
                .limit(batch)
                .with_for_update(skip_locked=True)
            )
        ).all()
        for row in rows:
            if row.topic in topics or row.key in keys:
                continue
            about = {"event_id": row.id, "topic": row.topic, "key": row.key}
            try:
                await send(row)
            except Exception as exc:
                verdict = says(exc)
                about |= {"error": type(exc).__name__, "status": str(getattr(exc, "status", ""))}
                row.attempts += 1
                if verdict != "refused":
                    OUTBOX_PUBLISHED.labels("failed").inc()
                if verdict in ("away", "scope"):
                    if first_time(row.id):
                        log.warning("outbox_waits", reason=verdict, **about)
                    return dealt, False
                if verdict != "refused":
                    if first_time(row.id):
                        log.error("outbox_event_held", held=verdict, **about)  # noqa: TRY400
                    if verdict == "topic":
                        topics.add(row.topic)
                    else:
                        keys.add(row.key)
                    continue
                private = row.topic == ANSWERS or row.refused == "deletion"
                row.refused = "deletion" if private else kind_of(row.payload)
                if first_time(f"aside:{row.id}"):
                    log.error("outbox_event_set_aside", kind=row.refused, **about)  # noqa: TRY400
                    OUTBOX_PUBLISHED.labels("refused").inc()
                if row.topic in OWN and row.refused == "deletion":
                    keys.add(row.key)
                    continue
            else:
                OUTBOX_PUBLISHED.labels("ok").inc()
                # sent on to another service: the mark stays until a person saw that it was done
                if row.refused != "deletion" or row.topic in OWN:
                    row.refused = None
                if forget and row.topic in OWN:
                    row.payload = b""
            row.published_at = now()
            dealt += 1
        if len(topics) + len(keys) == held:
            return dealt, not held


async def relay_once(services: Services, batch: int = 200) -> int:
    async def publish(row: OutboxEvent) -> None:
        await services.bus.publish(row.topic, CloudEvent.from_bytes(row.payload), key=row.key)

    async with services.sessionmaker() as session, session.begin():
        due = select(OutboxEvent).where(
            OutboxEvent.topic.not_in(OWN),
            or_(OutboxEvent.refused.is_(None), OutboxEvent.refused != "deletion"),
        )
        sent, _ = await deliver(session, due, publish, kafka_says, batch)
    return sent


async def answers_once(services: Services, batch: int = 20) -> bool:
    """Send the stored answers to Core. ``False`` while one of them still has to wait."""

    async def answer(row: OutboxEvent) -> None:
        await services.platform.dsr_result(row.key, json.loads(row.payload))

    async with services.sessionmaker() as session, session.begin():
        due = select(OutboxEvent).where(OutboxEvent.topic == ANSWERS)
        _, done = await deliver(session, due, answer, core_says, batch, forget=True)
    return done


async def again_once(services: Services, batch: int = 20) -> bool:
    """What could not be handled before: requests about a person's data until they are done, and
    what a person sent again. ``False`` while something still has to wait."""
    from ahanroba_api.events.consumers import receive

    passed_on = False

    async def act(row: OutboxEvent) -> None:
        nonlocal passed_on
        event = CloudEvent.from_bytes(row.payload)
        if row.topic == INCOMING:
            await receive(services, row.type, event)
        else:
            await services.bus.publish(row.topic, event, key=row.key)
            passed_on = True

    def says(exc: Exception) -> Verdict:
        """An event that failed again for a reason of its own is set aside again."""
        verdict = core_says(exc)
        return "refused" if verdict == "record" else verdict

    open_deletions = (OutboxEvent.refused == "deletion") & (OutboxEvent.topic != ANSWERS)
    async with services.sessionmaker() as session, session.begin():
        due = select(OutboxEvent).where(or_(OutboxEvent.topic == INCOMING, open_deletions))
        _, done = await deliver(session, due, act, says, batch, forget=True)
    return done and not passed_on


async def keep(services: Services, topic: str, payload: bytes) -> str:
    """Store an event of the bus that could not be handled, here or in another worker. Returns its
    mark; ``deletion`` stays open and is tried again."""
    try:
        subject = json.loads(payload).get("subject")
    except ValueError, AttributeError:
        subject = None
    private = kind_of(payload) == "deletion" or topic in ("core.dsr", "core.user")
    mark = "deletion" if private else "entry"
    origin = topic.removesuffix(DEAD)
    row = insert(
        OutboxEvent
    ).values(
        id="in_" + hashlib.sha256(payload).hexdigest()[:32],  # read twice, it is still one row
        topic=INCOMING if origin == topic else origin,
        key=str(subject or topic)[:80],
        type=origin[:80],
        payload=payload,
        attempts=0,
        published_at=None if private else now(),
        refused=mark,
    )
    async with services.sessionmaker() as session, session.begin():
        await session.execute(
            row.on_conflict_do_update(
                index_elements=[OutboxEvent.id],
                set_={"refused": mark, "published_at": row.excluded.published_at},
            )
        )
    return mark


async def outbox_state(services: Services) -> None:
    """The state of the outbox, read from the database: it survives a restart."""
    async with services.sessionmaker() as session:
        marks = await session.execute(
            select(OutboxEvent.refused, func.count())
            .where(OutboxEvent.refused.is_not(None))
            .group_by(OutboxEvent.refused)
        )
        found = {str(kind): int(number) for kind, number in marks}
        oldest = await session.scalar(
            select(func.min(OutboxEvent.created_at)).where(
                OutboxEvent.published_at.is_(None), OutboxEvent.refused.is_(None)
            )
        )
    for kind in ("deletion", "entry"):
        OUTBOX_REFUSED.labels(kind).set(found.get(kind, 0))
    OUTBOX_WAITING.set((now() - oldest).total_seconds() if oldest else 0)


async def relay_forever(services: Services, stop: asyncio.Event, interval: float = 0.5) -> None:
    answers_at = 0.0
    while not stop.is_set():
        try:
            if time.monotonic() >= answers_at:
                answered = await answers_once(services)
                if not await again_once(services) or not answered:
                    answers_at = time.monotonic() + 30
            sent = await relay_once(services)
        except Exception:
            log.exception("outbox_relay_failed")
            sent = 0
        if sent == 0:
            try:
                await asyncio.wait_for(stop.wait(), timeout=interval)
            except TimeoutError:
                continue
