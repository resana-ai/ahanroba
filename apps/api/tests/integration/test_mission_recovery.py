"""Mission recovery uses internal service auth, PostgreSQL row locks and a real outbox."""

import asyncio
from datetime import timedelta
from typing import Any

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from ahanroba_api.db import tenant_session
from ahanroba_api.jobs.mission_resume import resume_tenant
from ahanroba_api.models import OutboxEvent, SourcingMission
from ahanroba_api.services.core import now
from ahanroba_common.events import CloudEvent
from ahanroba_common.ids import new_id

from .test_every_tool import Verifier
from .test_every_tool import app as app

pytestmark = [pytest.mark.integration, pytest.mark.anyio]
type Sessions = async_sessionmaker[AsyncSession]
BASE = "/internal/v1/missions"
HEADER = {"authorization": "Bearer ahanroba-agent"}


async def as_service(self: Any, token: str) -> dict[str, Any]:
    return {"sub": token, "client_id": token, "token_use": "service"}


def paused(org: str, reason: str, *, approved: bool = False) -> SourcingMission:
    return SourcingMission(
        id=new_id("msn"),
        created_by="usr_owner",
        tenant_id=org,
        status="paused",
        status_reason=reason,
        title="Private fixture",
        brief="Private draft",
        updated_at=now() - timedelta(hours=1),
        brief_preview={"confirmed_by": "usr_owner", "confirmed_at": now().isoformat()}
        if approved
        else None,
    )


async def test_recovery_pages_and_scheduled_events_agree(
    app: FastAPI, sessions: Sessions, monkeypatch: pytest.MonkeyPatch
) -> None:
    org = new_id("org")
    eligible = [paused(org, "core_error_503") for _ in range(502)]
    eligible.append(paused(org, "core_error_429"))
    blocked = [
        paused(org, reason)
        for reason in ("manual", "core_error_403", "core_error_422", "core_error_5xx", "budget")
    ]
    pending = paused(org, "ai_unavailable")
    pending.brief_preview = {"approval_id": "still-waiting"}
    malformed = paused(org, "matching_unavailable")
    malformed.brief_preview = {"confirmed_by": True, "confirmed_at": 42}
    blocked.extend([pending, malformed])
    eligible[0].brief_preview = {"confirmed_at": now().isoformat(), "confirmed_by": "usr_owner"}
    recent = paused(org, "search_unavailable")
    recent.updated_at = now()
    async with tenant_session(sessions, org) as db:
        db.add_all([*eligible, *blocked, recent])
    async with tenant_session(sessions, org) as db:
        assert await resume_tenant(app.state.services, db, org) == {"queued": 503, "resumed": 503}
    expected = {m.id: m.status_reason for m in eligible}
    async with tenant_session(sessions, org) as db:
        raw = await db.scalars(select(OutboxEvent.payload).where(OutboxEvent.tenant_id == org))
        events = [CloudEvent.from_bytes(payload) for payload in raw]
        assert len(events) == len(expected)
        assert {e.data["mission_id"]: e.data["reason"] for e in events} == expected
        assert all(
            e.type == "ahanroba.mission.resume" and e.data["version"] == 1 and e.tenantid == org
            for e in events
        )

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        params = {"status": "paused", "recoverable": "true"}
        assert (await client.get(BASE, params=params)).status_code == 401
        assert (await client.get(BASE, params=params, headers=HEADER)).status_code == 403
        monkeypatch.setattr(Verifier, "verify", as_service)
        ids: list[str] = []
        while True:
            response = await client.get(BASE, params=params, headers=HEADER)
            assert response.status_code == 200, response.text
            body = response.json()
            assert len(body["items"]) <= 500
            ids.extend(item["id"] for item in body["items"] if item["tenant_id"] == org)
            if not body["next_cursor"]:
                break
            assert params.get("cursor", "") < body["next_cursor"]
            params["cursor"] = body["next_cursor"]
        assert ids == sorted(expected)


async def test_resume_claim_is_exclusive_and_does_not_override_a_person(
    app: FastAPI, sessions: Sessions, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(Verifier, "verify", as_service)
    org = new_id("org")
    ready = paused(org, "search_unavailable", approved=True)
    waiting = paused(org, "matching_unavailable", approved=False)
    waiting.brief_preview = {"approval_id": "pending"}
    planning = paused(org, "ai_unavailable")
    reviewed = paused(org, "core_error_503", approved=True)
    manual = paused(org, "manual", approved=True)
    rejected = paused(org, "core_error_403", approved=True)
    recent = paused(org, "ai_unavailable", approved=True)
    recent.updated_at = now()
    async with tenant_session(sessions, org) as db:
        db.add_all([ready, waiting, planning, reviewed, manual, rejected, recent])

    def claim(row: SourcingMission) -> dict[str, Any]:
        return {"tenant_id": org, "retry_version": 1, "retry_reason": row.status_reason}

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test", headers=HEADER
    ) as client:

        async def submit(row: SourcingMission) -> dict[str, Any]:
            response = await client.patch(f"{BASE}/{row.id}", json=claim(row))
            assert response.status_code == 200, response.text
            return dict(response.json())

        path = f"{BASE}/{ready.id}"
        foreign = await client.patch(path, json={**claim(ready), "tenant_id": new_id("org")})
        assert foreign.status_code == 404
        wrong_service = {"authorization": "Bearer ahanroba-import"}
        assert (
            await client.patch(path, headers=wrong_service, json=claim(ready))
        ).status_code == 403
        changed = await client.patch(path, json={**claim(ready), "status": "running"})
        assert changed.status_code == 422
        direct = await client.patch(path, json={"tenant_id": org, "status": "running"})
        assert direct.json()["stop"] is True
        first, second = await asyncio.gather(submit(ready), submit(ready))
        assert sorted([first["stop"], second["stop"]]) == [False, True]
        accepted = first if first.get("retry") else second
        assert accepted == {"retry": "run", "status": "running", "version": 2, "stop": False}
        assert (await submit(ready))["stop"]
        assert (await submit(planning)) == {
            "retry": "plan",
            "status": "paused",
            "version": 2,
            "stop": False,
        }
        retry = await client.patch(
            f"{BASE}/{planning.id}", json={**claim(planning), "retry_version": 2}
        )
        assert retry.json()["stop"] is True
        stale = {
            "tenant_id": org,
            "expected_version": 1,
            "status": "brief_pending",
            "brief_preview": {"approval_id": "stale"},
        }
        assert (await client.patch(f"{BASE}/{planning.id}", json=stale)).json()["stop"] is True
        assert (await client.get(path, params={"tenant_id": new_id("org")})).status_code == 404
        for row in (waiting, manual, rejected, recent):
            assert (await submit(row)) == {"status": "paused", "stop": True}

        # A later review invalidates even a queued event with the same reason.
        async with tenant_session(sessions, org) as db:
            current = await db.get_one(SourcingMission, reviewed.id)
            current.bump()
            current.updated_at = now() - timedelta(minutes=8)
        assert (await submit(reviewed))["stop"]
        async with tenant_session(sessions, org) as db:
            current = await db.get_one(SourcingMission, reviewed.id)
            current.status = "cancelled"
            current.status_reason = "cancelled_by_recruiter"
            current.bump()
        assert (await submit(reviewed)) == {"status": "cancelled", "stop": True}
    async with tenant_session(sessions, org) as db:
        for row in (waiting, manual, rejected, recent):
            current = await db.get_one(SourcingMission, row.id)
            assert current.status_reason == row.status_reason
            assert current.version == 1
            assert current.status == "paused"
        active = await db.get_one(SourcingMission, ready.id)
        assert active.status_reason is None
        assert active.brief_preview == ready.brief_preview
        raw = await db.scalars(select(OutboxEvent.payload).where(OutboxEvent.tenant_id == org))
        events = [CloudEvent.from_bytes(payload) for payload in raw]
        assert len(events) == 2
        assert {(e.type, e.data["mission_id"], e.data["retry_version"]) for e in events} == {
            ("ahanroba.mission.plan", planning.id, 2),
            ("ahanroba.mission.run", ready.id, 2),
        }
