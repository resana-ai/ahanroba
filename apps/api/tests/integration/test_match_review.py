"""Only currently reviewable evidence may support a sourcing suggestion."""

import secrets
from typing import Any

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from ahanroba_api.db import tenant_session
from ahanroba_api.models import ShortlistItem, SourcingMission, TalentRecord
from ahanroba_common.ids import new_id

from .test_every_tool import ORG, OWNER, SCOPES, Core, Verifier, world
from .test_every_tool import app as app

pytestmark = [pytest.mark.integration, pytest.mark.anyio]
type Sessions = async_sessionmaker[AsyncSession]


async def seed(sessions: Sessions) -> tuple[str, str, str]:
    ids = await world(sessions, "explain")
    async with tenant_session(sessions, ORG) as db:
        mission = await db.get_one(SourcingMission, ids["mission_id"])
        mission.must_have = ["Python", "5 years"]
        mission.nice_to_have = ["Redis"]
        record = await db.get_one(TalentRecord, ids["talent_id"])
        record.skills = ["python", "postgresql"]
        record.experience_years = 4
        item = await db.scalar(select(ShortlistItem).where(ShortlistItem.mission_id == mission.id))
        assert item
        item.evidence = [
            {"field": "email", "value": "private@example.org", "requirement": "Python"}
        ]
        return mission.id, item.id, record.id


async def human(self: Any, token: str) -> dict[str, Any]:
    return {"sub": OWNER, "scope": SCOPES, "client_id": token}


def headers(org: str = ORG) -> dict[str, str]:
    return {
        "authorization": "Bearer test",
        "x-resana-org": org,
        "idempotency-key": secrets.token_hex(16),
    }


async def test_evidence_missing_changed_and_immutable(
    sessions: Sessions, app: FastAPI, monkeypatch: pytest.MonkeyPatch
) -> None:
    mid, item_id, ref = await seed(sessions)
    base = f"/v1/missions/{mid}/shortlist"
    path = f"{base}/{item_id}/compare"
    revised = {"must_have": ["Python", "PostgreSQL", "۴ سال"], "nice_to_have": ["Kubernetes"]}
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        assert (await client.post(path, headers=headers(), json=revised)).status_code == 403
        monkeypatch.setattr(Verifier, "verify", human)
        assert (
            await client.post(path, headers=headers("org_other"), json=revised)
        ).status_code == 404
        assert (
            await client.post(path, headers=headers(), json={"must_have": ["female"]})
        ).status_code == 422
        original = await client.get(base, headers=headers())
        assert "private@example.org" not in original.text
        response = await client.post(path, headers=headers(), json=revised)
        assert response.status_code == 200, response.text
        result = response.json()
        assert result["before"]["missing"] == ["5 years", "Redis"]
        assert result["after"]["missing"] == ["Kubernetes"]
        assert result["after"]["covered"] == 3
        assert result["profile_ref"] == ref
        assert "private@example.org" not in response.text
        assert (await client.get(base, headers=headers())).json() == original.json()
        assert (await client.get(f"/v1/missions/{mid}", headers=headers())).json()["must_have"] == [
            "Python",
            "5 years",
        ]
        async with tenant_session(sessions, ORG) as db:
            (await db.get_one(TalentRecord, ref)).status = "do_not_contact"
        assert (await client.post(path, headers=headers(), json=revised)).status_code == 404
        hidden = (await client.get(base, headers=headers())).json()["items"][0]
        assert not hidden["evidence"]
        assert not hidden["display_name"]


async def test_network_profile_visibility(
    sessions: Sessions, app: FastAPI, monkeypatch: pytest.MonkeyPatch
) -> None:
    mid, _, _ = await seed(sessions)
    item_id = new_id("sli")
    async with tenant_session(sessions, ORG) as db:
        db.add(
            ShortlistItem(
                id=item_id,
                tenant_id=ORG,
                mission_id=mid,
                rank=2,
                source="network",
                talent_ref="network:prf_public",
            )
        )

    async def profile(self: Any, profile_id: str, *, org_id: str) -> dict[str, Any]:
        assert org_id == ORG
        return {
            "visible_fields": ["skills"],
            "skills": ["Python"],
            "experience_years": 10,
            "city": "Hidden",
        }

    monkeypatch.setattr(Verifier, "verify", human)
    monkeypatch.setattr(Core, "get_profile", profile, raising=False)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        path = f"/v1/missions/{mid}/shortlist/{item_id}/compare"
        for charged in (True, False):
            response = await client.post(path, headers=headers(), json={})
            assert response.status_code == 200, response.text
            result = response.json()
            assert result["charged"] is charged
            assert result["before"]["missing"] == ["5 years", "Redis"]
            assert "Hidden" not in response.text
