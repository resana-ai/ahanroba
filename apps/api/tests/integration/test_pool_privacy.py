from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from ahanroba_api.campaigns.lifecycle import issue_token
from ahanroba_api.db import tenant_session
from ahanroba_api.internal.router import commit_chunk
from ahanroba_api.internal.schemas import ChunkIn
from ahanroba_api.models import Enrollment, ImportBatch, Provenance, TimelineEvent
from ahanroba_common.ids import new_id

from .test_every_tool import ORG, OWNER, Core, Verifier, world
from .test_every_tool import app as app
from .test_match_review import Sessions, headers, human

pytestmark = [pytest.mark.integration, pytest.mark.anyio]


async def variants(app: FastAPI, sessions: Sessions) -> list[str]:
    batch = new_id("imp")
    async with tenant_session(sessions, ORG) as db:
        db.add(
            ImportBatch(
                id=batch,
                tenant_id=ORG,
                created_by=OWNER,
                status="committing",
                source_type="spreadsheet",
                declared_basis={"lawful_basis": "candidate_submitted"},
                attestation={},
            )
        )
    payload = ChunkIn(
        tenant_id=ORG,
        records=[
            {
                "row_ref": "import-row-4",
                "fields": {"name_fa": "سارا کریمی", "skills": ["python"], "city": "tehran"},
                "contacts": [{"type": "email", "value": "sara-first@candidate.test"}],
            },
            {
                "row_ref": "import-row-7",
                "fields": {"name_fa": "سارا كريمي", "skills": ["python"], "city": "tehran"},
                "contacts": [{"type": "email", "value": "sara-second@candidate.test"}],
            },
        ],
    )
    created = await commit_chunk(batch, 1, payload, app.state.services, None)
    assert created["created"] == 2, created
    assert created["suggestions"] == 1
    replay = await commit_chunk(batch, 1, payload, app.state.services, None)
    assert replay["replayed"]
    return list(created["talent_ids"])


async def test_reviewed_match_keeps_both_sources(
    app: FastAPI, sessions: Sessions, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(Verifier, "verify", human)
    a, b = await variants(app, sessions)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        results = (await client.get("/v1/merge-suggestions", headers=headers())).json()["items"]
        item = next(r for r in results if r["a"]["id"] == a)
        assert item["b"]["id"] == b
        path = f"/v1/talent/{a}/merge"
        body = {"other_id": b, "suggestion_id": item["id"]}
        bad = await client.post(
            path, headers=headers(), json={**body, "suggestion_id": new_id("ms")}
        )
        assert bad.status_code in (404, 409)
        merged = await client.post(path, headers=headers(), json=body)
        assert merged.status_code == 200, merged.text
        assert merged.json()["survivor_id"] == a
        assert (await client.post(path, headers=headers(), json=body)).status_code == 409
        assert (
            await client.post("/v1/merge-suggestions/" + item["id"] + "/dismiss", headers=headers())
        ).status_code == 409
    async with tenant_session(sessions, ORG) as db:
        evidence = await db.scalars(
            select(Provenance.evidence_ref).where(Provenance.talent_id == a)
        )
        assert set(evidence) == {"import-row-4", "import-row-7"}
        events = list(
            await db.scalars(select(TimelineEvent.kind).where(TimelineEvent.talent_id == a))
        )
        assert events.count("imported") == 2
        assert events.count("merged") == 1


async def test_withdrawal_stops_queue_and_hides_personalization(
    app: FastAPI, sessions: Sessions, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(Verifier, "verify", human)
    suppressed = []

    async def suppress(self: Any, org: str, channel: str, value: str, source: str) -> None:
        suppressed.append((org, channel))

    monkeypatch.setattr(Core, "suppress", suppress, raising=False)
    ids = await world(sessions, "pause_campaign")
    eid = new_id("enr")
    async with tenant_session(sessions, ORG) as db:
        db.add(
            Enrollment(
                id=eid,
                tenant_id=ORG,
                campaign_id=ids["campaign_id"],
                talent_id=ids["talent_id"],
                state="queued",
                channel="email",
                personal_line="To private@candidate.test",
                personalized_preview="Private contact",
                next_step_at=datetime.now(UTC) + timedelta(hours=1),
            )
        )
        token = await issue_token(
            db,
            ORG,
            ids["talent_id"],
            campaign_id=ids["campaign_id"],
            enrollment_id=eid,
            channel="email",
        )
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.post(f"/v1/public/preferences/{token}/unsubscribe")
        assert resp.status_code == 200, resp.text
        report = await client.get(
            "/v1/campaigns/" + ids["campaign_id"] + "/enrollments", headers=headers()
        )
        assert report.status_code == 200
        row = next(e for e in report.json()["items"] if e["id"] == eid)
        assert row["state"] == "unsubscribed"
        assert row["stopped_reason"] == "unsubscribed"
        assert "private@" not in report.text
        assert suppressed == [(ORG, "email")]
    async with tenant_session(sessions, ORG) as db:
        enrollment = await db.get_one(Enrollment, eid)
        assert enrollment.next_step_at is None
        assert enrollment.personalized_preview is None
        assert enrollment.core_enrollment_id is None
