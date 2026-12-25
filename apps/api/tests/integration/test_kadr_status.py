import base64
from collections.abc import Callable
from types import SimpleNamespace
from typing import Any

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from ahanroba_api.context import Ctx
from ahanroba_api.db import set_tenant
from ahanroba_api.domain.audience import in_kadr
from ahanroba_api.domain.org_settings import OrgSettings
from ahanroba_api.jobs.kadr_status_sync import sync_tenant
from ahanroba_api.models import (
    ContactPoint,
    OrgSettingsRow,
    Pool,
    PoolMembership,
    TalentRecord,
    TimelineEvent,
)
from ahanroba_api.services import captured, kadr
from ahanroba_api.settings import Settings
from ahanroba_common.auth import Principal
from ahanroba_common.crypto import ContactCipher
from ahanroba_common.errors import Problem

from .record_allowance import RecordPlan

pytestmark = [pytest.mark.integration, pytest.mark.anyio]

KADR = "http://kadr-api.localhost:8100"
TOKEN_URL = "http://core.localhost:8080/oauth/token"


def stack() -> SimpleNamespace:
    key = base64.b64encode(b"k" * 32).decode()
    return SimpleNamespace(
        platform=RecordPlan(),
        settings=Settings.model_validate(
            {
                "platform_client_secret": "x",
                "sending_domain": "mail.ahanroba.test",
                "contact_master_key": key,
                "contact_hash_key": "h" * 48,
                "s3_access_key": "s3",
                "s3_secret_key": "s3-secret",
                "kadr_api_url": KADR,
                "ecosystem_token_url": TOKEN_URL,
                "ecosystem_client_secret": "partner-dev-secret",
            }
        ),
        cipher=ContactCipher.from_b64(key),
        hash_key=("h" * 48).encode(),
    )


async def rows(sessions: async_sessionmaker[AsyncSession], org: str, model: Any) -> list[Any]:
    async with sessions() as session, session.begin():
        await set_tenant(session, org)
        return list((await session.scalars(select(model))).all())


class FakeKadr:
    def __init__(self) -> None:
        self.status = "new"
        self.down = False
        self.asked: list[list[str]] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        if str(request.url) == TOKEN_URL:
            return httpx.Response(200, json={"access_token": "partner", "expires_in": 600})
        if self.down:
            return httpx.Response(503, json={})
        if request.method == "POST":
            return httpx.Response(
                201, json={"application_id": "app_1", "job_id": "job_1", "duplicate": False}
            )
        ids = request.url.params.get_list("application_id")
        self.asked.append(ids)
        return httpx.Response(
            200,
            json={
                "items": [
                    {
                        "application_id": i,
                        "job_id": "job_1",
                        "job_title": "Backend engineer",
                        "status": self.status,
                        "changed_at": "2026-12-20T08:00:00Z",
                    }
                    for i in ids
                    if i == "app_1"
                ]
            },
        )


async def sent(
    sessions: async_sessionmaker[AsyncSession],
    org_id: str,
    fake: Callable[[httpx.Request], httpx.Response],
    **more: Any,
) -> str:
    kadr._tokens.clear()
    settings = OrgSettings(kadr_enabled=True, kadr_org_id="org_kadr_1", **more)
    async with sessions() as session, session.begin():
        await set_tenant(session, org_id)
        ctx = Ctx(
            stack(),  # type: ignore[arg-type]
            Principal(sub="usr_recruiter", scopes=frozenset(), org_id=org_id, role="recruiter"),
            session,
            "en",
        )
        session.add(
            OrgSettingsRow(id=org_id, tenant_id=org_id, settings=settings.model_dump(mode="json"))
        )
        session.add(
            Pool(
                id=f"pool_{org_id}",
                tenant_id=org_id,
                name="Engineers",
                visibility="team",
                owner_id="usr_recruiter",
            )
        )
        await session.flush()
        person = await captured.capture(
            ctx,
            name="Sara Rezaei",
            headline="Backend engineer",
            location="Tehran",
            emails=["sara.rezaei@candidate.test"],
            phones=[],
            links=[],
            skills=["Go"],
            summary="Payments.",
            experience=[],
            provider="linkedin",
            url="https://www.linkedin.com/in/sara-rezaei",
            pool_id=f"pool_{org_id}",
        )
        async with httpx.AsyncClient(transport=httpx.MockTransport(fake)) as http:
            await kadr.transfer(ctx, settings, person.talent_id, "job_1", http)
        return person.talent_id


async def sync(
    sessions: async_sessionmaker[AsyncSession],
    org_id: str,
    fake: Callable[[httpx.Request], httpx.Response],
) -> dict[str, int]:
    async with (
        sessions() as session,
        session.begin(),
        httpx.AsyncClient(transport=httpx.MockTransport(fake)) as http,
    ):
        await set_tenant(session, org_id)
        return await sync_tenant(stack(), session, org_id, http)  # type: ignore[arg-type]


async def record(sessions: async_sessionmaker[AsyncSession], org_id: str) -> TalentRecord:
    [row] = await rows(sessions, org_id, TalentRecord)
    return row


async def test_the_kadr_stage_comes_back_to_the_person_and_the_pool(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    org, fake = "org_status_1", FakeKadr()
    talent_id = await sent(sessions, org, fake, kadr_closed_stage="not_now")
    person = await record(sessions, org)
    assert (person.kadr_status, person.kadr_job_title) == ("new", "Backend engineer")
    assert in_kadr(person.kadr_candidate_ref, person.kadr_status)
    [member] = await rows(sessions, org, PoolMembership)
    assert member.stage == "handed_off"

    fake.status = "interview"
    assert await sync(sessions, org, fake) == {"checked": 1, "changed": 1}
    assert await sync(sessions, org, fake) == {"checked": 1, "changed": 0}
    person = await record(sessions, org)
    assert person.kadr_status == "interview"
    steps = [e for e in await rows(sessions, org, TimelineEvent) if e.kind == "kadr_stage"]
    assert [e.meta["to"] for e in steps] == ["new", "interview"]
    assert steps[-1].talent_id == talent_id

    fake.status = "rejected"
    assert (await sync(sessions, org, fake))["changed"] == 1
    [member] = await rows(sessions, org, PoolMembership)
    assert (member.stage, member.stage_reason) == ("not_now", "kadr_closed")
    person = await record(sessions, org)
    assert not in_kadr(person.kadr_candidate_ref, person.kadr_status)
    assert await rows(sessions, org, ContactPoint)


async def test_by_default_a_closed_person_stays_where_they_are(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    org, fake = "org_status_2", FakeKadr()
    await sent(sessions, org, fake)
    fake.status = "withdrawn"
    await sync(sessions, org, fake)
    [member] = await rows(sessions, org, PoolMembership)
    assert member.stage == "handed_off"


async def test_a_kadr_that_is_down_changes_nothing_and_is_asked_again(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    org, fake = "org_status_3", FakeKadr()
    await sent(sessions, org, fake)
    fake.status, fake.down = "offer", True
    with pytest.raises(Problem) as refused:
        await sync(sessions, org, fake)
    assert refused.value.slug == "kadr-unavailable"
    assert (await record(sessions, org)).kadr_status == "new"
    fake.down = False
    assert (await sync(sessions, org, fake))["changed"] == 1
    assert (await record(sessions, org)).kadr_status == "offer"


async def test_without_a_connection_nobody_is_asked_about(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    org, fake = "org_status_4", FakeKadr()
    await sent(sessions, org, fake)
    async with sessions() as session, session.begin():
        await set_tenant(session, org)
        row = await session.scalar(select(OrgSettingsRow))
        assert row is not None
        row.settings = {**row.settings, "kadr_enabled": False}
    before = len(fake.asked)
    assert await sync(sessions, org, fake) == {"checked": 0, "changed": 0}
    assert len(fake.asked) == before


async def test_repeated_receipt_preserves_closed_stage_during_status_outage(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    org, fake = "org_status_repeat", FakeKadr()
    person_id = await sent(sessions, org, fake, kadr_closed_stage="not_now")
    fake.status = "rejected"
    assert (await sync(sessions, org, fake))["changed"] == 1
    before = await record(sessions, org)

    def replay(request: httpx.Request) -> httpx.Response:
        if str(request.url) == TOKEN_URL:
            return fake(request)
        if request.method == "POST":
            return httpx.Response(
                201, json={"application_id": "app_1", "job_id": "job_1", "duplicate": True}
            )
        return httpx.Response(503)

    async with (
        sessions() as session,
        session.begin(),
        httpx.AsyncClient(transport=httpx.MockTransport(replay)) as http,
    ):
        await set_tenant(session, org)
        ctx = Ctx(
            stack(),  # type: ignore[arg-type]
            Principal(sub="usr_recruiter", scopes=frozenset(), org_id=org, role="recruiter"),
            session,
            "en",
        )
        settings = OrgSettings(
            kadr_enabled=True, kadr_org_id="org_kadr_1", kadr_closed_stage="not_now"
        )
        receipt = await kadr.transfer(ctx, settings, person_id, "job_1", http)
        assert receipt["duplicate"]
    after = await record(sessions, org)
    assert after.kadr_status == "rejected"
    assert after.kadr_job_title == "Backend engineer"
    assert before.kadr_checked_at == after.kadr_checked_at
    [member] = await rows(sessions, org, PoolMembership)
    assert (member.stage, member.stage_reason) == ("not_now", "kadr_closed")
    assert await sync(sessions, org, fake) == {"checked": 1, "changed": 0}
    steps = [e for e in await rows(sessions, org, TimelineEvent) if e.kind == "kadr_stage"]
    assert [e.meta["to"] for e in steps] == ["new", "rejected"]
