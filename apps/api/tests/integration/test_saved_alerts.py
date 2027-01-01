import asyncio
from collections.abc import AsyncIterator
from typing import Any

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from ahanroba_api.db import tenant_session
from ahanroba_api.models import (
    Notification,
    OutboxEvent,
    Pool,
    PoolMembership,
    SavedSearch,
    Tag,
    TalentRecord,
    TalentTag,
)
from ahanroba_common.ids import new_id

from .test_every_tool import Verifier
from .test_every_tool import app as app
from .test_mission_recovery import as_service

pytestmark = [pytest.mark.integration, pytest.mark.anyio]
type Sessions = async_sessionmaker[AsyncSession]
BASE = "/internal/v1/saved-searches"


@pytest.fixture
async def worker(app: FastAPI, monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[AsyncClient]:
    monkeypatch.setattr(Verifier, "verify", as_service)
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
        headers={"authorization": "Bearer ahanroba-search"},
    ) as client:
        yield client


def search(org: str, **filters: Any) -> SavedSearch:
    return SavedSearch(
        id=new_id("ss"),
        tenant_id=org,
        owner_id="usr_owner",
        query_text="Engineer",
        filters=filters,
        name="Morning list",
        alert="daily",
    )


async def snapshot(client: AsyncClient, saved: SavedSearch) -> dict[str, Any]:
    response = await client.get(BASE, params={"alert": "daily"})
    assert response.status_code == 200, response.text
    return next(item for item in response.json()["items"] if item["id"] == saved.id)


async def report(client: AsyncClient, item: dict[str, Any], count: int = 1) -> bool:
    response = await client.post(
        BASE + "/alerted",
        json={
            "tenant_id": item["tenant_id"],
            "saved_search_id": item["id"],
            "revision": item["revision"],
            "count": count,
        },
    )
    assert response.status_code == 200, response.text
    return bool(response.json()["ok"])


async def test_overlapping_results_emit_one_notification_and_one_outbox_event(
    worker: AsyncClient, sessions: Sessions
) -> None:
    org = new_id("org")
    saved = search(org)
    async with tenant_session(sessions, org) as db:
        db.add(saved)
    item = await snapshot(worker, saved)
    assert item["restrict_ids"] is None
    results = await asyncio.gather(report(worker, item), report(worker, item))
    assert sorted(results) == [False, True]
    assert not await report(worker, item, 0)
    async with tenant_session(sessions, org) as db:
        row = await db.get_one(SavedSearch, saved.id)
        assert row.last_alert_count == 1
        assert row.last_alert_at is not None
        notice = (await db.scalars(select(Notification))).one()
        assert notice.user_id == saved.owner_id
        assert notice.link == f"/search?saved={saved.id}"
        event = (await db.scalars(select(OutboxEvent).where(OutboxEvent.tenant_id == org))).one()
        assert event.type == "ahanroba.notification.requested"
    current = await snapshot(worker, saved)
    assert await report(worker, current, 0)
    async with tenant_session(sessions, org) as db:
        assert (await db.get_one(SavedSearch, saved.id)).last_alert_count == 0
        assert (await db.scalars(select(Notification.id))).one() == notice.id


@pytest.mark.parametrize("change", ["disable", "edit", "delete", "weekly"])
async def test_stale_result_does_not_notify_or_advance_the_cursor(
    worker: AsyncClient, sessions: Sessions, change: str
) -> None:
    org = new_id("org")
    saved = search(org)
    async with tenant_session(sessions, org) as db:
        db.add(saved)
    item = await snapshot(worker, saved)
    async with tenant_session(sessions, org) as db:
        current = await db.get_one(SavedSearch, saved.id)
        if change == "delete":
            await db.delete(current)
        elif change == "edit":
            current.filters = {"locations": ["tehran"]}
        else:
            current.alert = "none" if change == "disable" else "weekly"
    assert not await report(worker, item)
    async with tenant_session(sessions, org) as db:
        assert await db.scalar(select(Notification.id)) is None
        if change != "delete":
            assert (await db.get_one(SavedSearch, saved.id)).last_alert_at is None


async def test_pool_and_tag_intersection_is_current_and_specific_to_the_owner(
    worker: AsyncClient, sessions: Sessions
) -> None:
    org = new_id("org")
    pool_id = new_id("pool")
    tag_id = new_id("tag")
    saved = search(org, pool_id=pool_id, tag_ids=[tag_id])
    other_owner = search(org, pool_id=pool_id)
    other_owner.owner_id = "usr_colleague"
    foreign = search(new_id("org"), pool_id=pool_id, tag_ids=[tag_id])
    both, pool_only, tag_only = (new_id("tal") for _ in range(3))
    async with tenant_session(sessions, org) as db:
        db.add_all(
            [
                saved,
                other_owner,
                Pool(id=pool_id, tenant_id=org, name="Selected", owner_id=saved.owner_id),
                Tag(id=tag_id, tenant_id=org, name="Ready"),
            ]
        )
        for person in (both, pool_only, tag_only):
            db.add(
                TalentRecord(
                    id=person,
                    tenant_id=org,
                    primary_source="manual",
                    primary_basis="explicit_consent",
                )
            )
            if person != tag_only:
                db.add(PoolMembership(tenant_id=org, pool_id=pool_id, talent_ref=person))
            if person != pool_only:
                db.add(TalentTag(tenant_id=org, tag_id=tag_id, talent_id=person))
    async with tenant_session(sessions, foreign.tenant_id) as db:
        db.add(foreign)
    item = await snapshot(worker, saved)
    assert item["restrict_ids"] == [both]
    assert (await snapshot(worker, other_owner))["restrict_ids"] == []
    assert (await snapshot(worker, foreign))["restrict_ids"] == []
    async with tenant_session(sessions, org) as db:
        db.add(TalentTag(tenant_id=org, tag_id=tag_id, talent_id=pool_only))
    assert not await report(worker, item)
    current = await snapshot(worker, saved)
    assert current["restrict_ids"] == sorted([both, pool_only])
    assert await report(worker, current, 2)
