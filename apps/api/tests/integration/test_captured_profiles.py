import base64
from types import SimpleNamespace
from typing import Any

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from ahanroba_api.context import Ctx
from ahanroba_api.db import set_tenant
from ahanroba_api.domain.org_settings import OrgSettings
from ahanroba_api.models import (
    ContactPoint,
    OrgSettingsRow,
    Pool,
    PoolMembership,
    Provenance,
    TalentRecord,
    Task,
    TimelineEvent,
)
from ahanroba_api.services import captured
from ahanroba_api.settings import Settings
from ahanroba_common.auth import Principal
from ahanroba_common.crypto import ContactCipher
from ahanroba_common.errors import Problem

from .record_allowance import RecordPlan

pytestmark = [pytest.mark.integration, pytest.mark.anyio]

ORG = "org_capture_1"
OTHER = "org_capture_2"
PAGE = "https://www.linkedin.com/in/sara-rezaei"
EMAIL = "sara.rezaei@candidate.test"


def services(**settings: Any) -> SimpleNamespace:
    return SimpleNamespace(
        platform=RecordPlan(),
        settings=Settings.model_validate(
            {
                "platform_client_secret": "x",
                "sending_domain": "mail.ahanroba.test",
                "contact_master_key": base64.b64encode(b"k" * 32).decode(),
                "contact_hash_key": "h" * 48,
                "s3_access_key": "s3",
                "s3_secret_key": "s3-secret",
                **settings,
            }
        ),
        cipher=ContactCipher.from_b64(base64.b64encode(b"k" * 32).decode()),
        hash_key=("h" * 48).encode(),
    )


async def capture(
    sessions: async_sessionmaker[AsyncSession],
    *,
    org: str = ORG,
    user: str = "usr_recruiter",
    role: str = "recruiter",
    hub: SimpleNamespace | None = None,
    **fields: Any,
) -> captured.Captured:
    profile: dict[str, Any] = {
        "name": "Sara Rezaei",
        "headline": "Backend engineer at DigiNow",
        "location": "Tehran",
        "emails": [EMAIL],
        "phones": ["09121234567"],
        "links": ["https://quera.org/profile/sara", "javascript:alert(1)"],
        "skills": ["Go", "PostgreSQL", "go"],
        "summary": "Payments and ledgers.",
        "experience": [
            {"title": "Backend engineer", "company": "DigiNow", "from": "2022-03"},
            {"title": "", "company": ""},
        ],
        "provider": "linkedin",
        "url": f"{PAGE}/#about",
        "pool_id": None,
        **fields,
    }
    async with sessions() as session, session.begin():
        await set_tenant(session, org)
        ctx = Ctx(
            hub or services(),  # type: ignore[arg-type]
            Principal(sub=user, scopes=frozenset(), org_id=org, role=role),
            session,
            "en",
        )
        return await captured.capture(ctx, **profile)


async def rows(sessions: async_sessionmaker[AsyncSession], org: str, model: Any) -> list[Any]:
    async with sessions() as session, session.begin():
        await set_tenant(session, org)
        return list((await session.scalars(select(model))).all())


async def test_a_profile_is_kept_once_with_its_page_as_evidence(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    first = await capture(sessions)
    assert first.created is True
    assert first.matched_on is None
    assert first.pool_added is None
    assert first.github is None
    [record] = await rows(sessions, ORG, TalentRecord)
    assert record.id == first.talent_id
    assert record.name_en == "Sara Rezaei"
    assert record.name_fa is None
    assert record.headline == "Backend engineer at DigiNow"
    assert record.links == [PAGE, "https://quera.org/profile/sara"]
    assert record.companies == ["DigiNow"]
    assert record.experiences == [
        {"title": "Backend engineer", "company": "DigiNow", "from": "2022-03", "to": None}
    ]
    assert len(record.skills) == 2
    assert record.primary_basis == "unknown"
    assert record.primary_source == "manual"
    assert record.owner_id == "usr_recruiter"
    assert record.field_provenance == {"*": "linkedin"}
    [evidence] = await rows(sessions, ORG, Provenance)
    assert evidence.evidence_ref == PAGE
    assert evidence.lawful_basis == "unknown"
    assert evidence.description == "Profile on linkedin, read in a recruiter's browser"
    contacts = await rows(sessions, ORG, ContactPoint)
    assert sorted(c.type for c in contacts) == ["email", "phone"]
    assert all(EMAIL not in c.masked and c.value_encrypted != EMAIL for c in contacts)
    [task] = await rows(sessions, ORG, Task)
    assert task.kind == "review_unknown"
    assert task.talent_id == first.talent_id
    [event] = await rows(sessions, ORG, TimelineEvent)
    assert event.kind == "imported"
    assert event.summary == "Profile taken from linkedin"

    again = await capture(sessions, headline="Something else", url=PAGE)
    assert (again.talent_id, again.created, again.matched_on) == (
        first.talent_id,
        False,
        "source",
    )
    by_email = await capture(
        sessions,
        name="S. Rezaei",
        emails=[EMAIL.upper()],
        phones=[],
        links=["https://github.com/x/y"],
        provider="jobinja",
        url="https://jobinja.ir/cv/123/",
    )
    assert (by_email.talent_id, by_email.created, by_email.matched_on) == (
        first.talent_id,
        False,
        "email_or_phone",
    )
    by_phone = await capture(
        sessions,
        emails=[],
        phones=["+98 912 123 4567"],
        url="https://quera.org/profile/another",
    )
    assert by_phone.talent_id == first.talent_id
    [record] = await rows(sessions, ORG, TalentRecord)
    assert record.headline == "Backend engineer at DigiNow"
    assert record.links == [
        PAGE,
        "https://quera.org/profile/sara",
        "https://jobinja.ir/cv/123",
        "https://github.com/x/y",
        "https://quera.org/profile/another",
    ]
    assert len(await rows(sessions, ORG, Provenance)) == 1
    assert len(await rows(sessions, ORG, ContactPoint)) == 2
    assert len(await rows(sessions, ORG, Task)) == 1
    seen = [e.summary for e in await rows(sessions, ORG, TimelineEvent) if e.kind == "updated"]
    assert sorted(seen) == [
        "Seen again on jobinja",
        "Seen again on linkedin",
        "Seen again on linkedin",
    ]

    elsewhere = await capture(sessions, org=OTHER, user="usr_other", role="owner")
    assert elsewhere.created is True
    assert elsewhere.talent_id != first.talent_id
    assert len(await rows(sessions, ORG, TalentRecord)) == 1
    assert len(await rows(sessions, OTHER, TalentRecord)) == 1


async def test_names_pools_roles_and_bad_input(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    org = "org_capture_3"
    persian = await capture(
        sessions,
        org=org,
        name="علی محمدی",
        location="اصفهان",
        emails=[],
        phones=[],
        links=[],
        url="https://quera.org/profile/ali",
    )
    [record] = await rows(sessions, org, TalentRecord)
    assert record.id == persian.talent_id
    assert record.name_fa == "علی محمدی"
    assert record.name_en is None

    async with sessions() as session, session.begin():
        await set_tenant(session, org)
        pool = Pool(id="pool_capture_1", tenant_id=org, name="Browser", owner_id="usr_recruiter")
        session.add(pool)
    pooled = await capture(
        sessions,
        org=org,
        name="Mina Karimi",
        emails=[],
        phones=[],
        links=[],
        url="https://www.linkedin.com/in/mina",
        pool_id="pool_capture_1",
    )
    assert pooled.pool_added is True
    twice = await capture(
        sessions,
        org=org,
        name="Mina Karimi",
        emails=[],
        phones=[],
        links=[],
        url="https://www.linkedin.com/in/mina",
        pool_id="pool_capture_1",
    )
    assert (twice.created, twice.pool_added) == (False, False)
    members = await rows(sessions, org, PoolMembership)
    assert [(m.talent_ref, m.source) for m in members] == [(pooled.talent_id, "mcp")]

    with pytest.raises(Problem) as missing_pool:
        await capture(sessions, org=org, links=[], url="https://x.org/a", pool_id="pool_missing")
    assert missing_pool.value.slug == "not-found"
    with pytest.raises(Problem) as viewer:
        await capture(sessions, org=org, links=[], role="viewer", url="https://x.org/b")
    assert viewer.value.status == 403
    for bad in ("javascript:alert(1)", "ftp://x.org/c"):
        with pytest.raises(Problem):
            await capture(sessions, org=org, links=[], url=bad)
    with pytest.raises(Problem):
        await capture(
            sessions, org=org, name="  ", emails=[], phones=[], links=[], url="https://x.org/d"
        )
    assert len(await rows(sessions, org, TalentRecord)) == 2


async def test_a_github_account_brings_its_public_languages_through_the_hub(
    sessions: async_sessionmaker[AsyncSession], monkeypatch: pytest.MonkeyPatch
) -> None:
    org = "org_capture_4"
    calls: list[dict[str, Any]] = []

    async def hub_call(
        settings: Settings,
        linked: OrgSettings,
        provider: str,
        action: str,
        arguments: dict[str, Any],
        *,
        key: str | None = None,
    ) -> dict[str, Any] | None:
        calls.append(
            {
                "org": linked.kadr_org_id,
                "provider": provider,
                "action": action,
                "arguments": arguments,
                "key": key,
            }
        )
        if linked.kadr_org_id is None:
            return None
        return {
            "login": arguments["username"],
            "languages": [{"name": "Go", "repositories": 3}, {"name": "Rust", "repositories": 1}],
            "stars": 40,
            "repositories": 4,
            "last_push": "2026-11-20",
        }

    monkeypatch.setattr(captured.hub, "call", hub_call)
    plain = await capture(
        sessions,
        org=org,
        name="Reza Nouri",
        emails=[],
        phones=[],
        skills=["sql"],
        links=[],
        provider="github",
        url="https://github.com/reza-n",
    )
    assert plain.github is None
    assert calls[-1]["org"] is None

    async with sessions() as session, session.begin():
        await set_tenant(session, org)
        session.add(
            OrgSettingsRow(
                id=org,
                tenant_id=org,
                settings=OrgSettings(kadr_org_id="org_shared_9").model_dump(mode="json"),
            )
        )
    linked = await capture(
        sessions,
        org=org,
        name="Reza Nouri",
        emails=[],
        phones=[],
        skills=["sql"],
        links=["https://github.com/reza-n"],
        provider="linkedin",
        url="https://www.linkedin.com/in/reza-n",
    )
    assert linked.talent_id == plain.talent_id
    assert linked.created is False
    assert linked.matched_on == "profile_link"
    assert linked.github == {
        "login": "reza-n",
        "languages": ["Go", "Rust"],
        "stars": 40,
        "repositories": 4,
        "last_push": "2026-11-20",
    }
    assert calls[-1] == {
        "org": "org_shared_9",
        "provider": "github",
        "action": "signals",
        "arguments": {"username": "reza-n"},
        "key": f"talent:{plain.talent_id}:github:reza-n",
    }
    [record] = await rows(sessions, org, TalentRecord)
    assert len(record.skills) == 3
    assert record.field_provenance["skills"] == "github"
    events = [
        e
        for e in await rows(sessions, org, TimelineEvent)
        if e.kind == "updated" and e.meta.get("provider") == "github"
    ]
    assert len(events) == 1
    assert events[0].summary == "Public GitHub work read: Go, Rust"
    assert events[0].meta["stars"] == 40
    async with sessions() as session, session.begin():
        await set_tenant(session, org)
        count = await session.scalar(select(func.count()).select_from(TalentRecord))
    assert count == 1
