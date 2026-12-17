import asyncio
import json
from collections.abc import AsyncIterator
from typing import Any

from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse
from sqlalchemy import select

from ahanroba_api.api.deps import ImportsWrite, MissionsRead
from ahanroba_api.container import Services
from ahanroba_api.db import tenant_session
from ahanroba_api.models import ImportBatch, SourcingMission
from ahanroba_common.errors import PROBLEM_RESPONSES, Problem

router = APIRouter(tags=["live"])
TERMINAL_IMPORT = {"committed", "cancelled", "failed", "reverted"}
TERMINAL_MISSION = {"shortlist_ready", "budget_exhausted", "completed", "cancelled"}
MAX_SECONDS = 600
STREAM_RESPONSES: dict[int | str, dict[str, Any]] = {
    200: {
        "description": "Server-sent events: progress, then done or gone",
        "content": {
            "text/event-stream": {
                "schema": {
                    "type": "object",
                    "required": ["data"],
                    "properties": {
                        "event": {"enum": ["progress", "done", "gone"]},
                        "data": {
                            "type": "string",
                            "contentMediaType": "application/json",
                            "description": "JSON with id, status, progress, stats and version",
                        },
                    },
                }
            }
        },
    },
    404: PROBLEM_RESPONSES[404],
}


class EventStream(StreamingResponse):
    media_type = "text/event-stream"


async def _require(services: Services, tenant: str, model: Any, entity_id: str) -> None:
    async with tenant_session(services.sessionmaker, tenant) as session:
        if await session.scalar(select(model.id).where(model.id == entity_id)) is None:
            raise Problem(404, "not-found")


async def _poll(
    services: Services,
    tenant: str,
    model: Any,
    entity_id: str,
    terminal: set[str],
    request: Request,
) -> AsyncIterator[str]:
    last: str | None = None
    for _ in range(MAX_SECONDS):
        if await request.is_disconnected():
            return
        async with tenant_session(services.sessionmaker, tenant) as session:
            row = await session.scalar(select(model).where(model.id == entity_id))
            if row is None:
                yield "event: gone\ndata: {}\n\n"
                return
            payload = json.dumps(
                {
                    "id": row.id,
                    "status": row.status,
                    "progress": row.progress,
                    "stats": getattr(row, "stats", None),
                    "version": row.version,
                },
                ensure_ascii=False,
                default=str,
            )
        if payload != last:
            last = payload
            yield f"event: progress\ndata: {payload}\n\n"
        if json.loads(payload)["status"] in terminal:
            yield "event: done\ndata: {}\n\n"
            return
        yield ": keep-alive\n\n"
        await asyncio.sleep(1)


def _stream(gen: AsyncIterator[str]) -> EventStream:
    return EventStream(gen, headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@router.get("/imports/{batch_id}/events", response_class=EventStream, responses=STREAM_RESPONSES)
async def import_events(batch_id: str, request: Request, ctx: ImportsWrite) -> EventStream:
    await _require(ctx.services, ctx.org_id, ImportBatch, batch_id)
    return _stream(_poll(ctx.services, ctx.org_id, ImportBatch, batch_id, TERMINAL_IMPORT, request))


@router.get("/missions/{mission_id}/events", response_class=EventStream, responses=STREAM_RESPONSES)
async def mission_events(mission_id: str, request: Request, ctx: MissionsRead) -> EventStream:
    await _require(ctx.services, ctx.org_id, SourcingMission, mission_id)
    return _stream(
        _poll(ctx.services, ctx.org_id, SourcingMission, mission_id, TERMINAL_MISSION, request)
    )
