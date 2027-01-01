"""A page of campaigns reads its counts and ordered messages together."""

from typing import Any

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from ahanroba_api.db import tenant_session
from ahanroba_api.models import Campaign, CampaignStep, Enrollment, Reply
from ahanroba_common.ids import new_id

from .test_every_tool import ORG, world
from .test_every_tool import app as app
from .test_match_review import headers

pytestmark = [pytest.mark.integration, pytest.mark.anyio]


async def test_campaign_page_reads_three_queries(
    app: FastAPI,
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    source = [await world(sessions, "list_campaigns") for _ in range(15)]
    target = source[-1]
    async with tenant_session(sessions, ORG) as db:
        db.add(
            Enrollment(
                id=new_id("enr"),
                tenant_id=ORG,
                talent_id=target["talent_id"],
                campaign_id=target["campaign_id"],
                channel="email",
                state="queued",
            )
        )
        db.add(
            CampaignStep(
                id=new_id("stp"),
                tenant_id=ORG,
                campaign_id=target["campaign_id"],
                order=2,
                channel="email",
                subject="follow up",
                body="checking availability",
            )
        )
        engine = db.get_bind()

    reads = []

    def watch(_: Any, __: Any, statement: str, *args: Any) -> None:
        if statement.startswith("SELECT") and any(
            "FROM " + name in statement for name in ("campaigns", "campaign_steps", "enrollments")
        ):
            reads.append(statement)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        event.listen(engine, "before_cursor_execute", watch)
        try:
            page = await client.get("/v1/campaigns?limit=15", headers=headers())
        finally:
            event.remove(engine, "before_cursor_execute", watch)
        assert page.status_code == 200
        assert len(reads) == 3
        items = page.json()["items"]
        assert len(items) == 15
        by_id = {row["id"]: row for row in items}
        campaign = by_id[target["campaign_id"]]
        assert campaign["enrollment_counts"] == {"queued": 1}
        assert [s["order"] for s in campaign["steps"]] == [1, 2]
        empty = by_id[source[-2]["campaign_id"]]
        assert len(empty["steps"]) == 1
        assert empty["enrollment_counts"] == {}
        detail = await client.get("/v1/campaigns/" + campaign["id"], headers=headers())
        assert campaign == detail.json()
        other = await client.get("/v1/campaigns", headers=headers("org_no_campaigns"))
        assert other.json()["items"] == []


async def test_campaign_filters_precede_pagination_and_match_tools(
    app: FastAPI,
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    first = await world(sessions, "list_campaigns")
    second = await world(sessions, "list_campaigns")
    async with tenant_session(sessions, ORG) as db:
        row = await db.get_one(Campaign, first["campaign_id"])
        row.name = "بهار ۱۴۰۵"
        row.role_title = "پشتیبان Cloud 50%"
        partner = await db.get_one(Campaign, second["campaign_id"])
        partner.name = "بهار 1405"
        partner.role_title = "پشتيبان cloud"
    for _ in range(25):
        await world(sessions, "list_campaigns")
    path = "/v1/campaigns"
    filters = {"q": "پشتیبان 1405 CLOUD", "goal": "outreach", "status": "draft", "limit": "1"}
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        page = (await client.get(path, params=filters, headers=headers())).json()
        assert [row["id"] for row in page["items"]] == [second["campaign_id"]]
        assert page["next_cursor"]
        next_page = (
            await client.get(
                path, params={**filters, "cursor": page["next_cursor"]}, headers=headers()
            )
        ).json()
        assert [row["id"] for row in next_page["items"]] == [first["campaign_id"]]
        assert not next_page["next_cursor"]
        for mismatch in ({"status": "paused"}, {"goal": "nurture"}, {"q": "_"}, {"q": "Missing"}):
            result = await client.get(path, params={**filters, **mismatch}, headers=headers())
            assert result.status_code == 200
            assert result.json()["items"] == []
        scoped = (await client.get(path, params={"q": "%"}, headers=headers())).json()
        assert [row["id"] for row in scoped["items"]] == [first["campaign_id"]]
        denied = await client.get(path, params=filters, headers=headers("org_no_campaigns"))
        assert denied.json()["items"] == []
        too_long = await client.get(path, params={"q": "س" * 101}, headers=headers())
        assert too_long.status_code == 422

        async def tool(**overrides: str) -> dict[str, Any]:
            rpc = await client.post(
                "/mcp",
                headers={**headers(), "accept": "application/json, text/event-stream"},
                json={
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "tools/call",
                    "params": {
                        "name": "list_campaigns",
                        "arguments": {**filters, "limit": 1, **overrides},
                    },
                },
            )
            rpc.raise_for_status()
            result = rpc.json()["result"]
            assert isinstance(result, dict)
            return result

        campaign = (await tool())["structuredContent"]
        assert [item["campaign_id"] for item in campaign["items"]] == [second["campaign_id"]]
        assert campaign["next_cursor"] == page["next_cursor"]
        scoped_tool = (await tool(q="%"))["structuredContent"]
        assert [item["campaign_id"] for item in scoped_tool["items"]] == [first["campaign_id"]]
        assert (await tool(q="x" * 101))["isError"]


async def test_dashboard_totals_obey_filters_and_include_work_on_later_pages(
    app: FastAPI, sessions: async_sessionmaker[AsyncSession]
) -> None:
    org = new_id("org")
    ids = await world(sessions, "list_campaigns", org=org)
    tag = new_id("tag")
    async with tenant_session(sessions, org) as db:
        template = await db.get_one(Campaign, ids["campaign_id"])
        for n in range(105):
            db.add(
                Campaign(
                    id=new_id("cmp"),
                    tenant_id=org,
                    name=f"{tag} {n}",
                    goal="outreach",
                    role_title="Support",
                    audience_ref={"kind": "talent_ids", "talent_ids": [ids["talent_id"]]},
                    sender_id=ids["sender_id"],
                    owner_id=template.owner_id,
                    locale="en",
                    status="running" if n < 104 else "paused",
                )
            )
            db.add(
                Reply(
                    id=new_id("rpl"),
                    tenant_id=org,
                    talent_id=ids["talent_id"],
                    campaign_id=ids["campaign_id"],
                    channel="email",
                    confidence=0.9,
                    class_="other" if n == 0 else "interested",
                    human_override="interested" if n == 0 else ("not_now" if n == 1 else None),
                    handled=n == 2,
                    body="Private content must not be in a count",
                )
            )
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        inbox = {"class": "interested", "campaign_id": ids["campaign_id"], "handled": False}
        campaigns = {"status": "running", "q": tag}
        for path, query, expected in (
            ("/v1/campaigns", campaigns, 104),
            ("/v1/inbox", inbox, 103),
            ("/v1/inbox", {**inbox, "handled": True}, 1),
        ):
            opts = {**query, "count_only": True, "limit": 1}
            response = await client.get(path, params=opts, headers=headers(org))
            assert response.status_code == 200
            data = response.json()
            assert data["total"] == expected
            assert data["items"] == []
            assert not data.get("next_cursor")
            assert "Private content" not in response.text
            wrong = await client.get(path, params=opts, headers=headers("org_other_counts"))
            assert wrong.status_code == 200
            assert wrong.json()["total"] == 0

        first = (
            await client.get("/v1/inbox", params={**inbox, "limit": 100}, headers=headers(org))
        ).json()
        second = (
            await client.get(
                "/v1/inbox", params={**inbox, "cursor": first["next_cursor"]}, headers=headers(org)
            )
        ).json()
        assert len(first["items"]) == 100
        assert len(second["items"]) == 3
        assert len({row["id"] for row in first["items"] + second["items"]}) == 103
        for name, params, expected in (
            ("list_campaigns", campaigns, 104),
            (
                "list_replies",
                {"campaign_id": ids["campaign_id"], "reply_class": "interested", "handled": False},
                103,
            ),
        ):
            rpc = await client.post(
                "/mcp",
                headers={**headers(org), "accept": "application/json, text/event-stream"},
                json={
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "tools/call",
                    "params": {"name": name, "arguments": {**params, "limit": 1}},
                },
            )
            response = rpc.json()["result"]["structuredContent"]
            assert response["total"] == expected
            assert len(response["items"]) == 1
            assert "Private content" not in rpc.text
