from datetime import UTC, datetime, timedelta

import httpx
import pytest
from fastapi import FastAPI
from jsonschema import Draft202012Validator
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from ahanroba_api.api.v1 import admin, talent
from ahanroba_api.api.v1.admin import search_queue
from ahanroba_api.api.v1.talent import search_follow_ups
from ahanroba_api.context import Ctx, org_principal
from ahanroba_api.db import set_tenant
from ahanroba_api.models import Contactability, DsrTask, TalentRecord, Task
from ahanroba_api.schemas.queues import ComplianceQueueSearchIn, FollowUpSearchIn
from ahanroba_api.services import workspace
from ahanroba_common.auth import Principal
from ahanroba_common.errors import Problem, install_problem_handlers
from ahanroba_common.pagination import encode_cursor

from .test_kadr_status import stack

pytestmark = [pytest.mark.integration, pytest.mark.anyio]

COMPLIANCE = "/v1/compliance/queue/search"
FOLLOW_UPS = "/v1/follow-ups/search"


def _queue_app(sessions: async_sessionmaker[AsyncSession]) -> FastAPI:
    app = FastAPI()
    install_problem_handlers(app)
    app.state.services = stack()
    app.state.services.sessionmaker = sessions
    app.include_router(admin.router, prefix="/v1")
    app.include_router(talent.router, prefix="/v1")
    return app


def _request_contract(app: FastAPI, route: str) -> Draft202012Validator:
    spec = app.openapi()
    content = spec["paths"][route]["post"]["requestBody"]["content"]
    schema = content["application/json"]["schema"]
    return Draft202012Validator({**schema, "components": spec["components"]})


@pytest.mark.parametrize(
    ("route", "queue", "maximum"),
    [(COMPLIANCE, "unknown", 101), (FOLLOW_UPS, "today", 100)],
)
async def test_private_queue_input_contract(
    sessions: async_sessionmaker[AsyncSession], route: str, queue: str, maximum: int
) -> None:
    app = _queue_app(sessions)
    app.dependency_overrides[org_principal] = lambda: Principal(
        sub="usr_me",
        role="admin",
        org_id="org_queue_input",
        scopes=frozenset({"ahanroba.compliance:write", "ahanroba.talent:read"}),
    )
    validator = _request_contract(app, route)
    invalid_bodies = [
        {},
        {"queue": queue, "q": None},
        {"queue": queue, "q": "x" * 101},
        {"queue": queue, "q": "match\x00"},
        {"queue": queue, "unused": 0},
        *(
            {"queue": queue, "limit": invalid}
            for invalid in (True, "10", 3.5, None, 0, maximum + 1)
        ),
    ]
    if route == COMPLIANCE:
        invalid_bodies.extend(
            {"queue": queue, "offset": invalid}
            for invalid in (False, "0", 0.5, None, -1, 2_147_483_648)
        )
    else:
        invalid_bodies.extend(
            {"queue": queue, "cursor": invalid} for invalid in ("", "invalid_cursor", "x" * 513)
        )
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        for invalid_body in invalid_bodies:
            assert not validator.is_valid(invalid_body), invalid_body
            assert (await client.post(route, json=invalid_body)).status_code == 422
        if route == COMPLIANCE:
            for offset in (0, 2_147_483_647):
                request = {"queue": queue, "offset": offset}
                validator.validate(request)
                assert (await client.post(route, json=request)).status_code == 200
        else:
            # A plausible base64url envelope still needs the two-part page boundary.
            stamp = datetime.now(UTC)
            for cursor in (
                encode_cursor(stamp, "task_000", "extra"),
                encode_cursor(stamp, None),
                encode_cursor("not a timestamp", "task_from_the_previous_page"),
            ):
                invalid = {"queue": queue, "cursor": cursor}
                assert (await client.post(route, json=invalid)).status_code == 422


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
            found = await search_queue(
                ctx, ComplianceQueueSearchIn(queue=queue, q="كيان ۲۱۰ Tehran")
            )
            assert [r.id for r in found] == ["person_210"]
            last = await search_queue(ctx, ComplianceQueueSearchIn(queue=queue, offset=200))
            assert [r.id for r in last] == [f"person_{i}" for i in range(200, 211)]
        dsr_page = await search_queue(ctx, ComplianceQueueSearchIn(queue="dsr", offset=210))
        dsr_match = await search_queue(ctx, ComplianceQueueSearchIn(queue="dsr", q="dsr_000"))
        assert dsr_page[0]["id"] == dsr_match[0]["id"] == "dsr_000"
        assert not await search_queue(ctx, ComplianceQueueSearchIn(queue="unknown", q="%"))
        for queue in ("renew", "blocked", "late", "today"):
            first = await search_follow_ups(ctx, FollowUpSearchIn(queue=queue))
            assert len(first.items) == 100
            again = await search_follow_ups(
                ctx, FollowUpSearchIn(queue=queue, cursor=first.next_cursor)
            )
            assert len(again.items) == 100
            assert not ({x.id for x in again.items} & {x.id for x in first.items})
            last_page = await search_follow_ups(
                ctx, FollowUpSearchIn(queue=queue, cursor=again.next_cursor)
            )
            assert len(last_page.items) == 11
            found_page = await search_follow_ups(ctx, FollowUpSearchIn(queue=queue, q="كيان ۰۰۰"))
            assert [x.id for x in found_page.items] == [last_page.items[-1].id]
        assert not (await search_follow_ups(ctx, FollowUpSearchIn(queue="late", q="Secret"))).items
        row.status = "archived"
        await session.flush()
        assert not await search_queue(ctx, ComplianceQueueSearchIn(queue="unknown", q="210"))
        assert await search_queue(ctx, ComplianceQueueSearchIn(queue="retention", q="210"))
        recruiter = Ctx(
            ctx.services,
            Principal(sub="usr_me", role="recruiter", scopes=frozenset(), org_id=org),
            session,
            "en",
        )
        with pytest.raises(Problem):
            await search_queue(recruiter, ComplianceQueueSearchIn(queue="dsr"))
    async with sessions() as session, session.begin():
        await set_tenant(session, "org_other")
        other = Ctx(
            ctx.services,
            Principal(sub="usr_me", role="admin", scopes=frozenset(), org_id="org_other"),
            session,
            "en",
        )
        assert not await search_queue(other, ComplianceQueueSearchIn(queue="unknown"))
        assert not await search_queue(other, ComplianceQueueSearchIn(queue="dsr"))
        assert not (await search_follow_ups(other, FollowUpSearchIn(queue="late"))).items
        assert not (await search_follow_ups(other, FollowUpSearchIn(queue="renew"))).items

    app = _queue_app(sessions)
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
        compliance, follow_ups = COMPLIANCE, FOLLOW_UPS
        for route, queue, maximum, default in (
            (compliance, "unknown", 101, 26),
            (follow_ups, "today", 100, 100),
        ):
            validator = _request_contract(app, route)
            for fields, expected in (
                ({}, default),
                ({"limit": 20.0}, 20),
                ({"limit": maximum}, maximum),
            ):
                request = {"queue": queue, **fields}
                validator.validate(request)
                response = await client.post(route, json=request)
                assert response.status_code == 200
                rows = response.json()
                assert len(rows if route == compliance else rows["items"]) == expected
            if route == compliance:
                request = {"queue": queue, "offset": 2.0, "limit": 1.0}
                validator.validate(request)
                page = await client.post(route, json=request)
                assert [item["id"] for item in page.json()] == ["person_002"]
            else:
                for queue_kind in ("today", "blocked"):
                    request = {"queue": queue_kind, "limit": 1, "cursor": None}
                    validator.validate(request)
                    rows = (await client.post(route, json=request)).json()
                    assert rows["next_cursor"]
                    request["cursor"] = rows["next_cursor"]
                    validator.validate(request)
                    second = await client.post(route, json=request)
                    assert second.status_code == 200
                    assert second.json()["items"][0]["id"] != rows["items"][0]["id"]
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
        today = await search_follow_ups(ctx, FollowUpSearchIn(queue="today"))
        assert {row.id for row in today.items} == {"task_overdue", "task_last"}
        late = await search_follow_ups(ctx, FollowUpSearchIn(queue="late"))
        assert {row.id for row in late.items} == {"task_overdue"}
