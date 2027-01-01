import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from ahanroba_api.db import tenant_session
from ahanroba_api.models import Campaign, TalentTag, Task
from ahanroba_common.ids import new_id

from .test_every_tool import ORG, world
from .test_every_tool import app as app
from .test_match_review import headers

pytestmark = [pytest.mark.integration, pytest.mark.anyio]
type Sessions = async_sessionmaker[AsyncSession]


@pytest.mark.parametrize("action", ["task", "tag"])
async def test_repeated_selection_rejects_the_whole_batch(
    app: FastAPI, sessions: Sessions, action: str
) -> None:
    ids = await world(sessions, "list_campaigns")
    selected = [ids["other_id"], ids["talent_id"], ids["talent_id"]]
    data = (
        {"task": {"title": "Invite for onsite round", "due_at": "2030-06-01T09:00:00Z"}}
        if action == "task"
        else {"tag_id": ids["tag_id"]}
    )
    tasks = select(Task.id).where(Task.talent_id.in_(selected))
    tags = select(TalentTag.talent_id).where(
        TalentTag.talent_id.in_(selected), TalentTag.tag_id == ids["tag_id"]
    )
    async with tenant_session(sessions, ORG) as db:
        before_tasks = set(await db.scalars(tasks))
        before_tags = set(await db.scalars(tags))
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        result = await client.post(
            "/v1/talent/bulk",
            headers=headers(),
            json={"action": action, "talent_ids": selected, **data},
        )
        assert result.status_code == 422, result.text
    async with tenant_session(sessions, ORG) as db:
        assert set(await db.scalars(tasks)) == before_tasks
        assert set(await db.scalars(tags)) == before_tags


async def test_batch_at_draft_limit_never_displaces_another_id(
    app: FastAPI, sessions: Sessions
) -> None:
    ids = await world(sessions, "list_campaigns")
    campaign = ids["campaign_id"]
    audience = [new_id("tal") for _ in range(4999)]
    async with tenant_session(sessions, ORG) as db:
        draft = await db.get_one(Campaign, campaign)
        draft.audience_ref = {"kind": "talent_ids", "talent_ids": audience}
        version = draft.version
    body = {"action": "add_to_campaign", "campaign_id": campaign}
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        too_many = await client.post(
            "/v1/talent/bulk",
            headers=headers(),
            json={**body, "talent_ids": [ids["talent_id"], ids["other_id"]]},
        )
        assert too_many.status_code == 422, too_many.text
        async with tenant_session(sessions, ORG) as db:
            saved = await db.get_one(Campaign, campaign)
            assert saved.audience_ref["talent_ids"] == audience
            assert saved.version == version
        for _ in range(2):
            reply = await client.post(
                "/v1/talent/bulk",
                headers=headers(),
                json={**body, "talent_ids": [ids["talent_id"]]},
            )
            assert reply.status_code == 200, reply.text
            assert reply.json()["succeeded"] == 1
    async with tenant_session(sessions, ORG) as db:
        saved = await db.get_one(Campaign, campaign)
        assert set(saved.audience_ref["talent_ids"]) == {*audience, ids["talent_id"]}
        assert saved.version == version + 1
        assert saved.status == "draft"


async def test_all_missing_targets_leave_pool_reference_alone(
    app: FastAPI, sessions: Sessions
) -> None:
    ids = await world(sessions, "list_campaigns")
    audience = {"kind": "pool", "pool_id": ids["pool_id"]}
    async with tenant_session(sessions, ORG) as db:
        draft = await db.get_one(Campaign, ids["campaign_id"])
        draft.audience_ref = audience
        version = draft.version
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post(
            "/v1/talent/bulk",
            headers=headers(),
            json={
                "action": "add_to_campaign",
                "campaign_id": ids["campaign_id"],
                "talent_ids": [new_id("tal")],
            },
        )
        assert response.status_code == 200, response.text
        assert response.json()["failed"] == 1
    async with tenant_session(sessions, ORG) as db:
        saved = await db.get_one(Campaign, ids["campaign_id"])
        assert saved.audience_ref == audience
        assert saved.version == version
