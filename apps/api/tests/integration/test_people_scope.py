"""A job team's shared people are the same in the directory and in the assistant."""

import secrets
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from ahanroba_api.db import tenant_session
from ahanroba_api.jobs.task_due_reminders import remind_tenant
from ahanroba_api.models import (
    Note,
    Notification,
    Pool,
    PoolMembership,
    TalentRecord,
    Task,
    TimelineEvent,
)
from ahanroba_common.ids import new_id

from .test_every_tool import OWNER, SCOPES, Core, Verifier
from .test_every_tool import app as app

pytestmark = [pytest.mark.integration, pytest.mark.anyio]


async def test_people_in_shared_and_unshared_pools(
    app: FastAPI,
    sessions: async_sessionmaker[AsyncSession],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    org = f"org_people_{secrets.token_hex(4)}"
    ids = sorted((new_id("tal") for _ in range(137)), reverse=True)
    stamp = datetime.now(UTC)
    visible, hidden = new_id("pol"), new_id("pol")
    async with tenant_session(sessions, org) as session:
        for key, shared in ((visible, True), (hidden, False)):
            session.add(
                Pool(
                    id=key,
                    tenant_id=org,
                    name=f"Team {key}",
                    owner_id=OWNER,
                    visibility="team",
                    shared_with_hiring_managers=shared,
                )
            )
        for n, item in enumerate(ids):
            session.add(
                TalentRecord(
                    id=item,
                    tenant_id=org,
                    name_fa=f"آرش میرزایی‌نژاد {n}",
                    headline="مهندس ۲",
                    primary_source="cv_upload",
                    primary_basis="explicit_consent",
                    links=["https://example.test/private"],
                    created_at=stamp,
                )
            )
            session.add(PoolMembership(tenant_id=org, talent_ref=item, pool_id=hidden))
            if n >= 10:
                session.add(PoolMembership(tenant_id=org, talent_ref=item, pool_id=visible))

        hidden_task, shared_task, others_task, unlinked = (new_id("task") for _ in range(4))
        for key, ref, assignee, title in (
            (hidden_task, ids[0], "usr_hiring_manager", "Sensitive person follow up"),
            (shared_task, ids[-1], "usr_hiring_manager", "Follow up ۱۲"),
            (others_task, ids[-1], "usr_owner", "Private discussion"),
            (unlinked, None, "usr_hiring_manager", "General reminder"),
        ):
            session.add(
                Task(
                    id=key,
                    tenant_id=org,
                    talent_id=ref,
                    assignee_id=assignee,
                    kind="follow_up",
                    title=title,
                    source_ref="sensitive-private-thread",
                    due_at=stamp - timedelta(days=1),
                )
            )

    async def claims(self: Any, token: str) -> dict[str, Any]:
        return {
            "sub": f"usr_{token}",
            "scope": SCOPES,
            "client_id": "proof",
            "act": {"sub": "proof"},
        }

    async def membership(self: Any, user_id: str, org_id: str) -> dict[str, Any]:
        return {"allowed": org_id == org, "role": user_id.removeprefix("usr_")}

    monkeypatch.setattr(Verifier, "verify", claims)
    monkeypatch.setattr(Core, "authz_check", membership)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        headers = {
            "accept": "application/json, text/event-stream",
            "authorization": "Bearer hiring_manager",
            "x-resana-org": org,
        }
        filters = {"q": "مهندس 2", "status": "active"}
        seen = []
        for _ in range(7):
            rest = await client.get("/v1/talent", params=filters, headers=headers)
            assert rest.status_code == 200
            response = await client.post(
                "/mcp",
                headers=headers,
                json={
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "tools/call",
                    "params": {"name": "list_records", "arguments": filters},
                },
            )
            assert response.status_code == 200
            result = response.json()["result"]
            assert not result.get("isError")
            page = result["structuredContent"]
            assert page["total"] == rest.json()["total"] == 127
            rows = [r["id"] for r in page["items"]]
            assert rows == [r["id"] for r in rest.json()["items"]]
            seen.extend(rows)
            if not page.get("next_cursor"):
                break
            filters["cursor"] = page["next_cursor"]
        assert seen == ids[10:]
        hidden_name = {"q": "ميرزايي نژاد"}
        by_name = await client.get("/v1/talent", params=hidden_name, headers=headers)
        assert by_name.json()["total"] == 0
        assert (await client.get(f"/v1/talent/{ids[0]}", headers=headers)).status_code == 404
        detail = await client.get(f"/v1/talent/{ids[-1]}", headers=headers)
        assert detail.status_code == 200
        assert detail.json()["links"] == []
        assert [p["id"] for p in detail.json()["pools"]] == [visible]
        mine = await client.get("/v1/tasks", headers=headers)
        assert mine.status_code == 200
        assert {item["id"] for item in mine.json()["items"]} == {shared_task, unlinked}
        assert all(item["talent_name"] is None for item in mine.json()["items"])
        assert "Sensitive" not in mine.text
        assert "sensitive-private-thread" not in mine.text
        other = await client.get("/v1/tasks?assignee=usr_owner", headers=headers)
        assert other.status_code == 200
        assert not other.json()["items"]
        for key in (hidden_task, others_task):
            denied = await client.patch(
                f"/v1/tasks/{key}", headers=headers, json={"status": "done"}
            )
            assert denied.status_code == 404

        async def tasks(**arguments: Any) -> list[dict[str, Any]]:
            response = await client.post(
                "/mcp",
                headers=headers,
                json={
                    "jsonrpc": "2.0",
                    "id": 2,
                    "method": "tools/call",
                    "params": {"name": "list_tasks", "arguments": arguments},
                },
            )
            result = response.json()["result"]
            assert not result.get("isError")
            return list(result["structuredContent"]["items"])

        entries = await tasks(q="Follow up 12", due="overdue", mine=False)
        assert len(entries) == 1
        assert entries[0]["task_id"] == shared_task
        assert entries[0]["talent_name"] is None
        assert not await tasks(q="آرش")
        assert not await tasks(q="Sensitive")
        async with tenant_session(sessions, org) as session:
            totals = await remind_tenant(app.state.services, session, org)
            assert totals == {"reminded": 4}
            linked = (
                await session.scalars(select(Notification).where(Notification.kind == "task_due"))
            ).all()
            assert len(linked) == 4
            assert all(n.link == "/tasks" for n in linked)
            assert "Sensitive" not in str([(n.title, n.message) for n in linked])
            session.add(
                Notification(
                    id=new_id("ntf"),
                    tenant_id=org,
                    user_id="usr_hiring_manager",
                    kind="task_due",
                    title="Legacy private discussion",
                    link=f"/talent/{ids[0]}",
                    message={
                        "key": "task_due_soon",
                        "params": {"title": "Legacy private discussion"},
                    },
                )
            )
        cards = await client.get("/v1/notifications", headers=headers)
        assert cards.status_code == 200
        assert len(cards.json()) == 4
        assert all(token not in cards.text for token in ("Sensitive", "Legacy", ids[0]))

        reassigned = await client.patch(
            f"/v1/tasks/{shared_task}", headers=headers, json={"assignee_id": new_id("usr")}
        )
        assert reassigned.status_code == 403
        done = await client.patch(f"/v1/tasks/{unlinked}", headers=headers, json={"status": "done"})
        assert done.status_code == 200
        assert done.json()["status"] == "done"
        assert done.json()["source_ref"] is None

        headers["authorization"] = "Bearer owner"
        assert {item["task_id"] for item in await tasks(q="آرش", mine=False)} == {
            shared_task,
            others_task,
            hidden_task,
        }
        all_people = await client.get("/v1/talent", headers=headers)
        assert all_people.json()["total"] == 137
        owner_detail = await client.get(f"/v1/talent/{ids[-1]}", headers=headers)
        assert {p["id"] for p in owner_detail.json()["pools"]} == {visible, hidden}
        privileged = await client.get("/v1/talent", params=hidden_name, headers=headers)
        assert privileged.json()["total"] == 137
        headers["x-resana-org"] = "org_unrelated"
        assert (await client.get("/v1/talent", headers=headers)).status_code == 403


async def test_hidden_notes_and_archived_pool_events_do_not_reappear_in_activity(
    app: FastAPI, sessions: async_sessionmaker[AsyncSession]
) -> None:
    org = f"org_notes_{secrets.token_hex(4)}"
    talent = new_id("tal")
    hidden = new_id("pol")
    private, team, own = new_id("note"), new_id("note"), new_id("note")
    async with tenant_session(sessions, org) as session:
        session.add(
            TalentRecord(
                id=talent,
                tenant_id=org,
                primary_source="manual",
                primary_basis="explicit_consent",
                name_fa="آرش",
            )
        )
        for key, visibility, author in (
            (private, "private", "usr_other"),
            (own, "private", OWNER),
            (team, "team", "usr_other"),
        ):
            session.add(
                Note(
                    id=key,
                    tenant_id=org,
                    talent_id=talent,
                    author_id=author,
                    body=f"current {key}",
                    visibility=visibility,
                )
            )
            session.add(
                TimelineEvent(
                    id=new_id("evt"),
                    tenant_id=org,
                    talent_id=talent,
                    kind="note",
                    ref=key,
                    summary=f"old {key}",
                    actor_id=author,
                )
            )
        session.add(
            Pool(
                id=hidden, tenant_id=org, name="Private", owner_id="usr_other", visibility="private"
            )
        )
        session.add(
            TimelineEvent(
                id=new_id("evt"), tenant_id=org, talent_id=talent, kind="pool_added", ref=hidden
            )
        )
        session.add(
            TimelineEvent(
                id=new_id("evt"),
                tenant_id=org,
                talent_id=talent,
                kind="note",
                ref=new_id("note"),
                summary="Deleted note",
            )
        )
        session.add(
            TimelineEvent(
                id=new_id("evt"),
                tenant_id=org,
                talent_id=talent,
                kind="note",
                ref=None,
                summary="Standalone note",
            )
        )
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
        headers={
            "authorization": "Bearer test",
            "x-resana-org": org,
        },
    ) as client:
        root = f"/v1/talent/{talent}"
        notes = await client.get(root + "/notes")
        assert notes.status_code == 200
        assert {n["id"] for n in notes.json()} == {team, own}
        refused = await client.patch(f"/v1/notes/{private}", json={"body": "Not the author"})
        assert refused.status_code == 404
        assert (await client.delete(f"/v1/notes/{private}")).status_code == 404

        async def history() -> dict[str | None, str]:
            params = {"limit": "1"}
            rows = {}
            for _ in range(8):
                response = await client.get(root + "/timeline", params=params)
                assert response.status_code == 200
                page = response.json()
                for row in page["items"]:
                    rows[row["ref"]] = row["summary"]
                if not page["next_cursor"]:
                    return rows
                params["cursor"] = page["next_cursor"]
            raise AssertionError("Unbounded continuation")

        assert await history() == {
            team: f"current {team}",
            own: f"current {own}",
            None: "Standalone note",
        }
        result = await client.post(
            "/mcp",
            headers={"accept": "application/json, text/event-stream"},
            json={
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {
                    "name": "get_talent",
                    "arguments": {"talent_id": talent, "include": ["timeline"]},
                },
            },
        )
        events = result.json()["result"]["structuredContent"]["timeline"]
        assert {event["summary"] for event in events} == {
            f"current {team}",
            f"current {own}",
            "Standalone note",
        }
        changed = await client.patch(f"/v1/notes/{own}", json={"body": "Correction"})
        assert changed.status_code == 200
        assert (await history())[own] == "Correction"
        assert (await client.delete(f"/v1/notes/{own}")).status_code == 204
        assert own not in await history()

        created = await client.post(
            root + "/notes",
            headers={"Idempotency-Key": secrets.token_hex(16)},
            json={"body": "Visible only to me", "visibility": "private"},
        )
        assert created.status_code == 201
        note_id = created.json()["id"]
        assert (await history())[note_id] == "Visible only to me"
        async with tenant_session(sessions, org) as session:
            summaries = (
                await session.scalars(
                    select(TimelineEvent.summary).where(
                        TimelineEvent.ref.in_([note_id, own]), TimelineEvent.talent_id == talent
                    )
                )
            ).all()
            assert summaries == [None, None]
            stamp = datetime.now(UTC)
            for index in range(45):
                session.add(
                    TimelineEvent(
                        id=new_id("evt"),
                        tenant_id=org,
                        talent_id=talent,
                        kind="note",
                        at=stamp,
                        summary=f"Interaction {index}",
                    )
                )

        expected = {"Visible only to me", "Standalone note", f"current {team}"}
        expected.update(f"Interaction {i}" for i in range(45))
        observed: list[str] = []
        for first, length in ((1, 20), (21, 20), (41, 8), (61, 0)):
            result = await client.post(
                "/mcp",
                headers={"accept": "application/json, text/event-stream"},
                json={
                    "jsonrpc": "2.0",
                    "id": first,
                    "method": "tools/call",
                    "params": {
                        "name": "get_talent",
                        "arguments": {
                            "talent_id": talent,
                            "include": ["timeline"],
                            "rows_from": first,
                        },
                    },
                },
            )
            timeline = result.json()["result"]["structuredContent"]
            assert len(timeline["timeline"]) == length
            assert timeline["rows_shown"]["timeline"].endswith("of 48")
            assert ("more" in timeline) == (first < 41)
            observed.extend(row["summary"] for row in timeline["timeline"])
        assert len(observed) == len(expected)
        assert set(observed) == expected
