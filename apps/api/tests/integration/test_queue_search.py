from datetime import UTC, datetime, timedelta

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from ahanroba_api.api.v1 import admin, talent
from ahanroba_api.api.v1.admin import search_queue
from ahanroba_api.api.v1.talent import search_follow_ups
from ahanroba_api.context import Ctx, org_principal
from ahanroba_api.db import set_tenant
from ahanroba_api.models import Contactability, DsrTask, TalentRecord, Task
from ahanroba_api.services import workspace
from ahanroba_common.auth import Principal
from ahanroba_common.errors import Problem, install_problem_handlers

from .test_kadr_status import stack

pytestmark = [pytest.mark.integration, pytest.mark.anyio]


async def test_private_queues_reach_later_matches(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    org = "org_queue_admin"
    stamp = datetime.now(UTC) - timedelta(days=1)
    async with sessions() as session, session.begin():
        await set_tenant(session, org)
        ctx = Ctx(
            stack(),  # type: ignore[arg-type]
            Principal(sub="usr_me", role="admin", scopes=frozenset(), org_id=org),
            session,
            "en",
        )
        for i in range(211):
            tag = f"{i:03}"
            row = TalentRecord(
                id=f"person_{tag}",
                tenant_id=org,
                created_at=stamp,
                name_en=f"Applicant {tag}",
                name_fa=f"کیان {tag}",
                primary_basis="unknown",
                primary_source="manual",
                retention_until=stamp,
                location="Tehran",
                skills=["Rust"],
            )
            session.add_all(
                [
                    row,
                    Task(
                        id=f"task_{tag}",
                        title=f"Follow up {tag}",
                        kind="call",
                        tenant_id=org,
                        talent_id=row.id,
                        assignee_id="usr_me",
                        due_at=stamp,
                        created_at=stamp,
                    ),
                    DsrTask(
                        id=f"dsr_{tag}",
                        kind="access",
                        source="core",
                        tenant_id=org,
                        created_at=stamp,
                        due_at=stamp,
                    ),
                    Contactability(
                        tenant_id=org,
                        talent_id=row.id,
                        channel="email",
                        state="blocked",
                        reason="test",
                    ),
                    Contactability(
                        tenant_id=org,
                        talent_id=row.id,
                        channel="sms",
                        state="re_permission_only",
                        reason="test",
                    ),
                ]
            )
        session.add(
            Task(
                id="task_unassigned",
                title="Secret",
                kind="call",
                tenant_id=org,
                assignee_id="someone_else",
                due_at=stamp,
            )
        )
        await session.flush()
        for queue in ("unknown", "retention"):
            found = await search_queue(ctx, queue, q="كيان ۲۱۰ Tehran")
            assert [r.id for r in found] == ["person_210"]
            last = await search_queue(ctx, queue, offset=200)
            assert [r.id for r in last] == [f"person_{i}" for i in range(200, 211)]
        assert (await search_queue(ctx, "dsr", offset=210))[0]["id"] == "dsr_000"
        assert (await search_queue(ctx, "dsr", q="dsr_000"))[0]["id"] == "dsr_000"
        assert not await search_queue(ctx, "unknown", q="%")
        for queue in ("renew", "blocked", "late", "today"):
            first = await search_follow_ups(ctx, queue)
            assert len(first.items) == 100
            again = await search_follow_ups(ctx, queue, cursor=first.next_cursor)
            assert len(again.items) == 100
            assert not ({x.id for x in again.items} & {x.id for x in first.items})
            last_page = await search_follow_ups(ctx, queue, cursor=again.next_cursor)
            assert len(last_page.items) == 11
            found_page = await search_follow_ups(ctx, queue, q="كيان ۰۰۰")
            assert [x.id for x in found_page.items] == [last_page.items[-1].id]
        assert not (await search_follow_ups(ctx, "late", q="Secret")).items
        row.status = "archived"
        await session.flush()
        assert not await search_queue(ctx, "unknown", q="210")
        assert await search_queue(ctx, "retention", q="210")
        recruiter = Ctx(
            ctx.services,
            Principal(sub="usr_me", role="recruiter", scopes=frozenset(), org_id=org),
            session,
            "en",
        )
        with pytest.raises(Problem):
            await search_queue(recruiter, "dsr")
    async with sessions() as session, session.begin():
        await set_tenant(session, "org_other")
        other = Ctx(
            ctx.services,
            Principal(sub="usr_me", role="admin", scopes=frozenset(), org_id="org_other"),
            session,
            "en",
        )
        assert not await search_queue(other, "unknown")
        assert not await search_queue(other, "dsr")
        assert not (await search_follow_ups(other, "late")).items
        assert not (await search_follow_ups(other, "renew")).items

    app = FastAPI()
    install_problem_handlers(app)
    app.state.services = stack()
    app.state.services.sessionmaker = sessions
    app.include_router(admin.router, prefix="/v1")
    app.include_router(talent.router, prefix="/v1")
    current = Principal(
        sub="usr_me",
        role="admin",
        org_id=org,
        scopes=frozenset({"ahanroba.compliance:write", "ahanroba.talent:read"}),
    )
    app.dependency_overrides[org_principal] = lambda: current
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        compliance = "/v1/compliance/queue/search"
        follow_ups = "/v1/follow-ups/search"
        for route, queue in ((compliance, "unknown"), (follow_ups, "today")):
            for invalid in (True, "10", 3.5):
                result = await client.post(route, json={"queue": queue, "limit": invalid})
                assert result.status_code == 422
        result = await client.post(compliance, json={"queue": "unknown", "offset": False})
        assert result.status_code == 422
        # Browsers encode an unset optional query parameter as an empty string.
        missing = await client.get("/v1/kadr/jobs")
        empty = await client.get("/v1/kadr/jobs", params={"cursor": ""})
        assert missing.status_code == empty.status_code == 409
        replies = await client.post(compliance, json={"queue": "unknown", "q": "کیان ۲۰۹"})
        assert replies.status_code == 200
        assert [r["id"] for r in replies.json()] == ["person_209"]
        assert (
            await client.post(compliance, json={"queue": "unknown", "offset": -1})
        ).status_code == 422
        assert (
            await client.post(compliance, json={"queue": "dsr", "limit": 500})
        ).status_code == 422
        for queue in ("today", "blocked"):
            page = await client.post(follow_ups, json={"queue": queue, "q": "کیان ۰۰۷"})
            assert page.status_code == 200
            assert [r["id"] for r in page.json()["items"]] == [
                "task_007" if queue == "today" else "person_007"
            ]
        current = Principal(sub="usr_me", role="viewer", org_id=org, scopes=current.scopes)
        assert (await client.post(compliance, json={"queue": "dsr"})).status_code == 403
        assert (await client.post(follow_ups, json={"queue": "renew"})).status_code == 403
        current = Principal(sub="usr_me", role="owner", org_id=org, scopes=frozenset())
        assert (await client.post(compliance, json={"queue": "dsr"})).status_code == 403
        assert (await client.post(follow_ups, json={"queue": "today"})).status_code == 403


async def test_tasks_due_today_include_the_last_local_minute(
    sessions: async_sessionmaker[AsyncSession],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    org = "org_queue_local_time"
    now = datetime(2026, 12, 27, 19, 0, tzinfo=UTC)
    monkeypatch.setattr(workspace, "now", lambda: now)
    local_midnight = datetime(2026, 12, 27, 20, 30, tzinfo=UTC)
    async with sessions() as session, session.begin():
        await set_tenant(session, org)
        ctx = Ctx(
            stack(),  # type: ignore[arg-type]
            Principal(sub="usr_me", role="admin", scopes=frozenset(), org_id=org),
            session,
            "en",
        )
        for name, due in (
            ("overdue", now - timedelta(seconds=1)),
            ("last", local_midnight - timedelta(microseconds=1)),
            ("tomorrow", local_midnight),
        ):
            session.add(
                Task(
                    id=f"task_{name}",
                    tenant_id=org,
                    assignee_id="usr_me",
                    kind="call",
                    title=name,
                    due_at=due,
                )
            )
        await session.flush()
        today = await search_follow_ups(ctx, "today")
        assert {row.id for row in today.items} == {"task_overdue", "task_last"}
        late = await search_follow_ups(ctx, "late")
        assert {row.id for row in late.items} == {"task_overdue"}
