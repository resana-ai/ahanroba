import asyncio
from types import SimpleNamespace
from typing import cast
from uuid import uuid4

import httpx
import pytest
from fastapi import APIRouter, FastAPI, Request
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from ahanroba_api.container import Services
from ahanroba_api.http import AhanrobaRoute, IdempotencyKey, idempotency_guard
from ahanroba_common.errors import install_problem_handlers

pytestmark = [pytest.mark.anyio, pytest.mark.integration]


async def test_retry_keeps_one_result_per_caller(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    app = FastAPI()
    install_problem_handlers(app)
    router = APIRouter(route_class=AhanrobaRoute)
    services = cast(Services, SimpleNamespace(sessionmaker=sessions))
    calls: list[str] = []
    entered, finish = asyncio.Event(), asyncio.Event()

    @router.post("/export", status_code=201)
    async def export(request: Request, key: IdempotencyKey, target: str) -> dict[str, str]:
        await idempotency_guard(request, services, "org:owner:/export", key)
        calls.append(target)
        entered.set()
        await finish.wait()
        return {"target": target}

    app.include_router(router)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
        headers={"Idempotency-Key": uuid4().hex},
    ) as client:
        first = asyncio.create_task(client.post("/export?target=one"))
        try:
            await asyncio.wait_for(entered.wait(), timeout=10)
            assert (await client.post("/export?target=one")).status_code == 409
            assert (await client.post("/export?target=two")).status_code == 422
        finally:
            finish.set()
        created = await first
        replay = await client.post("/export?target=one")
        assert created.status_code == replay.status_code == 201
        assert replay.headers["idempotent-replayed"] == "true"
        assert replay.json() == created.json()
        assert calls == ["one"]
