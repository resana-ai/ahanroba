from typing import Any

import structlog
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from ahanroba_common.bus import EventBus
from ahanroba_common.events import SOURCE_CORE, CloudEvent, make_event
from ahanroba_common.ids import new_id
from resana_core.models import OutboxEvent
from resana_core.security import utcnow

log = structlog.get_logger()


def emit(
    session: AsyncSession,
    type_: str,
    data: dict[str, Any],
    *,
    topic: str,
    org_id: str | None,
    subject: str | None = None,
) -> CloudEvent:
    event = make_event(type_, data, source=SOURCE_CORE, subject=subject, tenant_id=org_id)
    session.add(
        OutboxEvent(
            id=new_id("obx"),
            topic=topic,
            key=subject or org_id,
            event=event.model_dump(mode="json", exclude_none=True),
        )
    )
    return event


async def relay(
    sessionmaker: async_sessionmaker[AsyncSession], bus: EventBus, batch: int = 200
) -> int:
    async with sessionmaker() as session, session.begin():
        rows = (
            await session.scalars(
                select(OutboxEvent)
                .where(OutboxEvent.published_at.is_(None))
                .order_by(OutboxEvent.created_at, OutboxEvent.id)
                .limit(batch)
                .with_for_update(skip_locked=True)
            )
        ).all()
        for row in rows:
            event = CloudEvent.model_validate(row.event)
            await bus.publish(row.topic, event, key=row.key)
            row.published_at = utcnow()
        if rows:
            log.info("outbox_relayed", count=len(rows))
        return len(rows)
