"""The business write and the authenticated replay response share one transaction."""

import asyncio
from dataclasses import replace
from datetime import timedelta
from types import SimpleNamespace
from typing import Any
from uuid import uuid4

import httpx
import pytest
from fastapi import APIRouter, FastAPI
from sqlalchemy import event, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from ahanroba_api import http
from ahanroba_api.api.deps import Idem, TalentWrite
from ahanroba_api.context import org_principal
from ahanroba_api.db import tenant_session
from ahanroba_api.domain.enums import Role
from ahanroba_api.http import AhanrobaRoute
from ahanroba_api.models import IdempotencyRecord, Tag
from ahanroba_common.auth import Actor, Principal
from ahanroba_common.crypto import ContactCipher
from ahanroba_common.errors import install_problem_handlers
from ahanroba_common.ids import new_id

pytestmark = [pytest.mark.anyio, pytest.mark.integration]


class Application:
    def __init__(self, sessions: async_sessionmaker[AsyncSession]) -> None:
        app = FastAPI()
        install_problem_handlers(app)
        app.state.services = SimpleNamespace(sessionmaker=sessions, cipher=ContactCipher(b"a" * 32))
        router = APIRouter(route_class=AhanrobaRoute)
        self.org = "org_" + uuid4().hex[:18]
        self.who = Principal(
            sub="person",
            role=Role.OWNER,
            org_id=self.org,
            scopes=frozenset({"ahanroba.talent:write"}),
        )
        app.dependency_overrides[org_principal] = lambda: self.who
        self.entered = asyncio.Event()
        self.finish = asyncio.Event()
        self.calls = 0
        self.sessions = sessions

        @router.post("/create", dependencies=[Idem], status_code=201)
        async def create(ctx: TalentWrite) -> dict[str, str]:
            ctx.require_person()
            self.calls += 1
            record = Tag(id=new_id("tag"), name="Added " + str(self.calls), tenant_id=ctx.org_id)
            ctx.session.add(record)
            await ctx.session.flush()
            self.entered.set()
            if self.calls == 1:
                await self.finish.wait()
            return {"id": record.id}

        self.client = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://test",
            headers={"Idempotency-Key": uuid4().hex},
        )
        app.include_router(router)

    async def ids(self) -> list[str]:
        async with tenant_session(self.sessions, self.org) as session:
            return list(await session.scalars(select(Tag.id)))


async def test_receipt_failure_rolls_back_insert(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    service = Application(sessions)
    service.finish.set()
    async with service.client as client:
        async with sessions() as probe:
            engine = probe.get_bind()

        def fail(_: Any, __: Any, statement: str, *args: Any) -> None:
            if statement.startswith("UPDATE") and "idempotency_keys" in statement:
                raise RuntimeError("receipt unavailable")

        event.listen(engine, "before_cursor_execute", fail)
        try:
            with pytest.raises(RuntimeError, match="receipt unavailable"):
                await client.post("/create")
        finally:
            event.remove(engine, "before_cursor_execute", fail)
        assert await service.ids() == []
        created = await client.post("/create")
        assert created.status_code == 201
        replay = await client.post("/create")
        assert replay.headers["idempotent-replayed"] == "true"
        assert [created.json()["id"]] == await service.ids()


async def test_slow_holder_is_not_displaced_after_grace_period(
    sessions: async_sessionmaker[AsyncSession], monkeypatch: pytest.MonkeyPatch
) -> None:
    app = Application(sessions)
    monkeypatch.setattr(http, "IN_PROGRESS_GRACE", timedelta(0))
    async with app.client as client:
        original = asyncio.create_task(client.post("/create"))
        try:
            await asyncio.wait_for(app.entered.wait(), 8)
            second = await asyncio.wait_for(client.post("/create"), 3)
        finally:
            app.finish.set()
            first = await original
        assert first.status_code == 201
        assert second.status_code == 409
        assert app.calls == 1
        assert await app.ids() == [first.json()["id"]]


async def test_existing_receipt_still_requires_scope_role_and_person(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    app = Application(sessions)
    app.finish.set()
    async with app.client as client:
        created = await client.post("/create")
        assert created.status_code == 201
        owner = app.who
        for change in (
            replace(owner, role=Role.VIEWER),
            replace(owner, scopes=frozenset()),
            replace(owner, actor=Actor(sub="resana-core", run_id="r1")),
        ):
            app.who = change
            denied = await client.post("/create")
            assert denied.status_code == 403
            assert created.json()["id"] not in denied.text
        app.who = owner
        replay = await client.post("/create")
        assert replay.json() == created.json()
        assert replay.headers["idempotent-replayed"] == "true"
        assert app.calls == 1


async def test_confidential_results_are_invalidated_on_erasure(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    app = Application(sessions)
    app.finish.set()
    async with app.client as client:
        created = await client.post("/create")
        assert created.status_code == 201
        async with sessions() as db, db.begin():
            saved = await db.scalar(
                select(IdempotencyRecord).where(
                    IdempotencyRecord.key == client.headers["Idempotency-Key"]
                )
            )
            assert saved is not None
            assert created.json()["id"] not in str(saved.response)
            await http.redact_receipts(db, "another")
        assert (await client.post("/create")).json() == created.json()
        async with sessions() as db, db.begin():
            await http.redact_receipts(db, app.org)
        after = await client.post("/create")
        assert after.status_code == 409
        assert created.json()["id"] not in after.text
        assert app.calls == 1


async def test_tenant_claim_and_replay_need_only_one_connection(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    async with sessions() as db:
        url = db.get_bind().url
    engine = create_async_engine(url, pool_size=1, max_overflow=0, pool_timeout=1)
    try:
        app = Application(async_sessionmaker(engine, expire_on_commit=False))
        app.finish.set()
        async with app.client as client:
            first = await client.post("/create")
            assert first.status_code == 201
            repeated = await asyncio.wait_for(
                asyncio.gather(*(client.post("/create") for _ in range(4))), 8
            )
            for reply in repeated:
                assert reply.status_code == 201
                assert reply.headers["idempotent-replayed"] == "true"
                assert reply.json() == first.json()
            assert app.calls == 1
            assert await app.ids() == [first.json()["id"]]
    finally:
        await engine.dispose()
