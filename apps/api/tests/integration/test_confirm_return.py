"""Recruiters resolve a disputed absence on the original running sequence only."""

from datetime import UTC, date, datetime, timedelta
from typing import Any
from unittest.mock import AsyncMock

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from ahanroba_api.db import tenant_session
from ahanroba_api.models import (
    AuditEntry,
    Campaign,
    ContactPreference,
    Enrollment,
    Reply,
    Sender,
    Task,
)
from ahanroba_api.services import core
from ahanroba_common.ids import new_id
from ahanroba_common.platform import CoreUnavailable

from .test_every_tool import OWNER, SCOPES, Verifier, world
from .test_every_tool import app as app
from .test_match_review import headers

ORG = "org_confirm_return"
pytestmark = [pytest.mark.integration, pytest.mark.anyio]
type Sessions = async_sessionmaker[AsyncSession]
TODAY = datetime(2029, 10, 10, 8, tzinfo=UTC)
CHOICE = {"return_date": "2029-10-29"}


@pytest.fixture
def resume(app: FastAPI, monkeypatch: pytest.MonkeyPatch) -> AsyncMock:
    async def recruiter(self: Verifier, token: str) -> dict[str, Any]:
        claims: dict[str, Any] = {
            "sub": OWNER,
            "scope": f"{SCOPES} ahanroba.inbox:write",
            "client_id": token,
        }
        if token == "agent":
            claims["act"] = {"sub": token}
        return claims

    monkeypatch.setattr(Verifier, "verify", recruiter)
    monkeypatch.setattr(core, "now", lambda: TODAY)
    call = AsyncMock()
    monkeypatch.setattr(app.state.services.platform, "resume_enrollment", call)
    return call


async def pending(sessions: Sessions, *, blocked: str = "") -> tuple[str, str]:
    ids = await world(sessions, "pause_campaign", org=ORG)
    talent = ids["talent_id"]
    enrollment = new_id("enr")
    reply = new_id("rep")
    async with tenant_session(sessions, ORG) as db:
        campaign = await db.get_one(Campaign, ids["campaign_id"])
        campaign.core_sequence_id = new_id("seq")
        if blocked == "paused":
            campaign.status = "paused"
            campaign.pause_reason = "sender_health"
        if blocked == "sender":
            (await db.get_one(Sender, ids["sender_id"])).health = "suspended"
        if blocked == "opt_out":
            db.add(
                ContactPreference(
                    tenant_id=ORG,
                    id=new_id("cpf"),
                    talent_id=talent,
                    source="reply",
                    state="opted_out",
                )
            )
        db.add(
            Enrollment(
                tenant_id=ORG,
                id=enrollment,
                talent_id=talent,
                campaign_id=campaign.id,
                state="unsubscribed" if blocked == "stopped" else "active",
                channel="email",
                core_enrollment_id=new_id("enr"),
                next_step_at=TODAY,
            )
        )
        db.add(
            Reply(
                id=reply,
                tenant_id=ORG,
                talent_id=talent,
                campaign_id=campaign.id,
                enrollment_id=enrollment,
                class_="auto_reply",
                channel="email",
                confidence=1.0,
                needs_review=True,
                body="تا ۷ یا ۸ آبان در مرخصی هستم.",
                received_at=TODAY,
            )
        )
        if blocked == "new_reply":
            db.add(
                Reply(
                    id=new_id("rep"),
                    tenant_id=ORG,
                    talent_id=talent,
                    campaign_id=campaign.id,
                    enrollment_id=enrollment,
                    class_="auto_reply",
                    channel="email",
                    confidence=1.0,
                    received_at=TODAY + timedelta(seconds=1),
                )
            )
    return reply, enrollment


async def test_confirmation_records_one_decision_and_replays(
    app: FastAPI, sessions: Sessions, resume: AsyncMock
) -> None:
    rid, eid = await pending(sessions)
    path = f"/v1/inbox/{rid}"
    key = headers(ORG)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        before = (await client.get(path, headers=headers(ORG))).json()
        assert before["needs_review"]
        assert before["confirmed_return_date"] is None
        assert before["return_window"] == {"first": "2029-10-11", "last": "2030-02-07"}
        same = await client.post(
            f"{path}/classify", headers=headers(ORG), json={"reply_class": "auto_reply"}
        )
        assert same.status_code == 409
        delegated = await client.post(
            f"{path}/confirm-return",
            headers={**headers(ORG), "authorization": "Bearer agent"},
            json=CHOICE,
        )
        assert delegated.status_code == 403
        assert delegated.json()["code"] == "human_decision_required"
        resume.assert_not_awaited()
        result = await client.post(f"{path}/confirm-return", headers=key, json=CHOICE)
        assert result.status_code == 200
        assert result.json() == CHOICE
        replay = await client.post(f"{path}/confirm-return", headers=key, json=CHOICE)
        assert replay.status_code == 200
        assert replay.headers["Idempotent-Replayed"] == "true"
        assert replay.json() == CHOICE
        other = await client.post(
            f"{path}/confirm-return", headers=headers(ORG), json={"return_date": "2029-10-30"}
        )
        assert other.status_code == 409
        after = (await client.get(path, headers=headers(ORG))).json()
        assert after["confirmed_return_date"] == CHOICE["return_date"]
        assert after["return_window"] is None
        assert not after["needs_review"]
        assert after["handled"]
        assert after["human_override"] == "auto_reply"
        assert after["snooze_until"] is None
        assert after["body"] == before["body"]
        queue = await client.get(
            "/v1/inbox",
            headers=headers(ORG),
            params={"class": "needs_review", "campaign_id": after["campaign_id"]},
        )
        assert queue.json()["items"] == []
    async with tenant_session(sessions, ORG) as db:
        e = await db.get_one(Enrollment, eid)
        campaign = await db.get_one(Campaign, e.campaign_id)
        stored = await db.get_one(Reply, rid)
        assert not stored.needs_review
        assert stored.confirmed_return_date == date(2029, 10, 29)
        assert e.next_step_at == datetime(2029, 10, 29, 9, tzinfo=UTC)
        assert e.state == "active"
        assert campaign.status == "running"
        resume.assert_awaited_once_with(
            campaign.core_sequence_id, e.core_enrollment_id, e.next_step_at.isoformat(), org_id=ORG
        )
        assert await db.scalar(select(Task.id).where(Task.source_ref == rid)) is None
        audit = (
            await db.scalars(
                select(AuditEntry).where(
                    AuditEntry.action == "reply.return_confirmed", AuditEntry.target == rid
                )
            )
        ).one()
        assert audit.actor_id == OWNER
        assert audit.meta["return_date"] == CHOICE["return_date"]


async def test_reject_bad_dates_and_keep_review_open_until_core_confirms(
    app: FastAPI, sessions: Sessions, resume: AsyncMock
) -> None:
    rid, eid = await pending(sessions)
    path = f"/v1/inbox/{rid}/confirm-return"
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        for day in (None, "", 0, "2029-02-29", "2029-10-11T00:00:00", "2029-10-10", "2030-02-08"):
            response = await client.post(path, headers=headers(ORG), json={"return_date": day})
            assert response.status_code == 422
        resume.assert_not_awaited()
        resume.side_effect = [CoreUnavailable("resume"), None]
        key = headers(ORG)
        assert (await client.post(path, headers=key, json=CHOICE)).status_code == 503
        async with tenant_session(sessions, ORG) as db:
            reply = await db.get_one(Reply, rid)
            assert reply.needs_review
            assert not reply.handled
            assert reply.human_override is None
            assert reply.confirmed_return_date is None
            assert (await db.get_one(Enrollment, eid)).next_step_at == TODAY
        assert (await client.post(path, headers=key, json=CHOICE)).status_code == 200
    assert resume.await_count == 2
    assert resume.await_args_list[0] == resume.await_args_list[1]


async def test_an_existing_later_step_cannot_be_brought_forward(
    app: FastAPI, sessions: Sessions, resume: AsyncMock
) -> None:
    rid, eid = await pending(sessions)
    later = TODAY + timedelta(days=30)
    async with tenant_session(sessions, ORG) as db:
        (await db.get_one(Enrollment, eid)).next_step_at = later
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        result = await client.post(
            f"/v1/inbox/{rid}/confirm-return",
            headers=headers(ORG),
            json={"return_date": "2029-10-11"},
        )
        assert result.status_code == 200
    assert resume.await_args is not None
    assert resume.await_args.args[2] == later.isoformat()
    async with tenant_session(sessions, ORG) as db:
        assert (await db.get_one(Enrollment, eid)).next_step_at == later
        assert (await db.get_one(Reply, rid)).confirmed_return_date == date(2029, 10, 11)


@pytest.mark.parametrize(
    ("blocked", "status"),
    [("opt_out", 409), ("stopped", 409), ("paused", 409), ("sender", 423), ("new_reply", 409)],
)
async def test_confirmation_never_reactivates_a_blocked_or_stale_enrollment(
    app: FastAPI, sessions: Sessions, resume: AsyncMock, blocked: str, status: int
) -> None:
    rid, eid = await pending(sessions, blocked=blocked)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        result = await client.post(
            f"/v1/inbox/{rid}/confirm-return", headers=headers(ORG), json=CHOICE
        )
        assert result.status_code == status
    resume.assert_not_awaited()
    async with tenant_session(sessions, ORG) as db:
        assert (await db.get_one(Enrollment, eid)).next_step_at == TODAY
        assert (await db.get_one(Reply, rid)).needs_review
