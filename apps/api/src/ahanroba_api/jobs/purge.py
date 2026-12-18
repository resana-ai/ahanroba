from datetime import timedelta
from typing import Any

from sqlalchemy import delete, select

from ahanroba_api.container import Services
from ahanroba_api.db import tenant_session
from ahanroba_api.jobs.runner import main as run_job
from ahanroba_api.models import (
    ExportJob,
    IdempotencyRecord,
    NetworkView,
    OutboxEvent,
    PreferenceToken,
    ProcessedEvent,
    WebhookDelivery,
)
from ahanroba_api.services.core import now

NETWORK_VIEW_TTL = timedelta(days=90)
EXPORT_TTL = timedelta(days=7)
IDEMPOTENCY_TTL = timedelta(hours=24)
PROCESSED_TTL = timedelta(days=30)
OUTBOX_TTL = timedelta(days=7)
WEBHOOK_DELIVERY_TTL = timedelta(days=30)


async def run(services: Services) -> dict[str, Any]:
    current = now()
    async with tenant_session(services.sessionmaker, None) as session:
        exports = (
            await session.scalars(
                select(ExportJob).where(ExportJob.created_at < current - EXPORT_TTL)
            )
        ).all()
        for job in exports:
            if job.file_key:
                await services.storage.delete_prefix(job.file_key)
            await session.delete(job)
        views = await session.execute(
            delete(NetworkView).where(NetworkView.viewed_at < current - NETWORK_VIEW_TTL)
        )
        tokens = await session.execute(
            delete(PreferenceToken).where(PreferenceToken.expires_at < current)
        )
        idem = await session.execute(
            delete(IdempotencyRecord).where(
                IdempotencyRecord.created_at < current - IDEMPOTENCY_TTL
            )
        )
        processed = await session.execute(
            delete(ProcessedEvent).where(ProcessedEvent.processed_at < current - PROCESSED_TTL)
        )
        outbox = await session.execute(
            delete(OutboxEvent).where(
                OutboxEvent.published_at.is_not(None),
                OutboxEvent.published_at < current - OUTBOX_TTL,
                OutboxEvent.refused.is_(None),  # what was set aside waits for a person
            )
        )
        deliveries = await session.execute(
            delete(WebhookDelivery).where(
                WebhookDelivery.status != "pending",
                WebhookDelivery.created_at < current - WEBHOOK_DELIVERY_TTL,
            )
        )
    return {
        "exports": len(exports),
        "network_views": int(getattr(views, "rowcount", 0) or 0),
        "preference_tokens": int(getattr(tokens, "rowcount", 0) or 0),
        "idempotency_keys": int(getattr(idem, "rowcount", 0) or 0),
        "processed_events": int(getattr(processed, "rowcount", 0) or 0),
        "outbox": int(getattr(outbox, "rowcount", 0) or 0),
        "webhook_deliveries": int(getattr(deliveries, "rowcount", 0) or 0),
    }


def main() -> None:
    run_job("purge", run)


if __name__ == "__main__":
    main()
