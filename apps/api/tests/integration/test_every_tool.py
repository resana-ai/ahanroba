"""Every tool of the manifest is called once, with valid values, against the real API and a real
database. A tool that calls a route that is gone, or sends it something it refuses, fails here.

Each call has records of its own, so one tool cannot spoil the next. Core, Redis, storage and the
search service are stand-ins: the routes, their rules and the database are real."""

import asyncio
import base64
import secrets
import time
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from functools import partial
from types import SimpleNamespace
from typing import Any, cast

import httpx
import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from ahanroba_api.campaigns.capacity import check_capacity, pending_emails
from ahanroba_api.container import SearchClient, Services
from ahanroba_api.db import tenant_session
from ahanroba_api.main import create_app
from ahanroba_api.mcp.catalog import ACTIONS, CATALOG
from ahanroba_api.models import (
    Campaign,
    CampaignStep,
    Contactability,
    ContactPoint,
    Enrollment,
    MergeSuggestion,
    MessageTemplate,
    Note,
    OutboundMessage,
    Pool,
    PoolMembership,
    Provenance,
    SavedSearch,
    Sender,
    ShortlistItem,
    SourcingMission,
    Tag,
    TalentRecord,
    Task,
)
from ahanroba_api.settings import Settings
from ahanroba_common.crypto import ContactCipher
from ahanroba_common.errors import Problem
from ahanroba_common.ids import new_id

from .every_tool import Addresses, NoValueError, Repeats, arguments, refused

pytestmark = [pytest.mark.integration, pytest.mark.anyio]

ORG = "org_every_tool"
OWNER = "usr_owner"
SCOPES = " ".join(sorted({scope for _, scope in CATALOG.values()}))
KEY = base64.b64encode(b"k" * 32).decode()
BODY = "سلام {{first_name}} {{provenance}} {{preference_url}} {{unsubscribe_url}}"
# tool -> why it cannot be called here
NOT_CALLED = {
    "list_kadr_jobs": "asks Kadr itself; covered by test_kadr_handoff",
    "send_to_kadr": "writes in Kadr itself; covered by test_kadr_handoff",
    "check_kadr_status": "asks Kadr itself; covered by test_kadr_status",
}


class Verifier:
    async def verify(self, token: str) -> dict[str, Any]:
        """The token of a test is the name of the agent that acts for the owner."""
        return {"sub": OWNER, "scope": SCOPES, "client_id": token, "act": {"sub": token}}


class Core:
    """Core as these tools need it; whatever else is sent gets an empty answer."""

    async def authz_check(self, user_id: str, org_id: str) -> dict[str, Any]:
        return {"allowed": True, "role": "owner"}

    async def org_members(self, org_id: str) -> list[dict[str, Any]]:
        return [{"user_id": OWNER, "name": "نگار احمدی", "role": "owner", "status": "active"}]

    async def create_approval(self, *_: Any, **__: Any) -> dict[str, Any]:
        return {"approval_id": f"apr_{secrets.token_hex(4)}", "status": "pending"}

    async def entitlements(self, org_id: str) -> dict[str, Any]:
        """Each call makes a mission of its own; the plan must not end after five."""
        return {"plan": "pro", "entitlements": {"ahanroba:missions_per_month": 1000}}

    async def start_agent_run(self, *_: Any, **__: Any) -> dict[str, Any]:
        return {"id": f"run_{secrets.token_hex(4)}", "status": "running"}

    async def chat_json(self, *_: Any, **__: Any) -> tuple[dict[str, Any], dict[str, Any]]:
        return {}, {}

    def __getattr__(self, name: str) -> Any:
        if name.startswith("_"):
            raise AttributeError(name)

        async def answer(*_: Any, **__: Any) -> dict[str, Any]:
            return {}

        return answer


class Memory:
    """The few Redis commands the API uses."""

    def __init__(self) -> None:
        self.held: dict[str, Any] = {}
        self.queued: list[Any] = []

    async def get(self, key: str) -> Any:
        return self.held.get(key)

    async def set(self, key: str, value: Any, **options: Any) -> bool:
        if options.get("nx") and key in self.held:
            return False
        self.held[key] = value.encode() if isinstance(value, str) else value
        return True

    async def delete(self, *keys: str) -> int:
        return sum(self.held.pop(key, None) is not None for key in keys)

    async def ping(self) -> bool:
        return True

    def pipeline(self, *_: Any, **__: Any) -> Memory:
        return self

    def incrby(self, key: str, cost: int) -> None:
        self.held[key] = int(self.held.get(key, 0)) + cost
        self.queued.append(self.held[key])

    def expire(self, key: str, seconds: int) -> None:
        self.queued.append(True)

    async def execute(self) -> list[Any]:
        done, self.queued = self.queued, []
        return done


async def nothing(*_: Any, **__: Any) -> None:
    return None


@pytest.fixture
async def app(sessions: async_sessionmaker[AsyncSession], database: str) -> AsyncIterator[FastAPI]:
    settings = Settings.model_validate(
        {
            "database_url": database,
            "platform_client_secret": "x",
            "sending_domain": "mail.ahanroba.test",
            "contact_master_key": KEY,
            "contact_hash_key": "h" * 48,
            "s3_access_key": "s3",
            "s3_secret_key": "s3-secret",
            "run_outbox_inline": False,
        }
    )
    found = {"search_id": "srch_every_tool", "parsed_filters": {}, "own": {"items": [], "total": 0}}
    searching = httpx.MockTransport(lambda _: httpx.Response(200, json=found))
    tokens = cast(Any, SimpleNamespace(token=lambda: nothing()))
    services = Services(
        settings=settings,
        engine=None,
        sessionmaker=sessions,
        redis=cast(Any, Memory()),
        platform=cast(Any, Core()),
        bus=cast(Any, SimpleNamespace(publish=nothing, close=nothing)),
        cipher=ContactCipher.from_b64(KEY),
        hash_key=("h" * 48).encode(),
        storage=cast(Any, SimpleNamespace(ensure_bucket=nothing)),
        search=SearchClient("http://search.test", tokens, searching),
        user_verifier=cast(Any, Verifier()),
        service_verifier=cast(Any, Verifier()),
    )
    application = create_app(settings, services)
    async with application.router.lifespan_context(application):
        yield application


async def world(
    sessions: async_sessionmaker[AsyncSession], tool: str, *, org: str = ORG
) -> dict[str, Any]:
    mark = secrets.token_hex(3)
    ids = {
        name: new_id(prefix)
        for name, prefix in {
            "talent_id": "tal",
            "other_id": "tal",
            "pool_id": "pol",
            "mission_id": "mis",
            "campaign_id": "cmp",
            "template_id": "tpl",
            "sender_id": "snd",
            "tag_id": "tag",
            "note_id": "not",
            "task_id": "tsk",
            "saved_id": "sav",
            "suggestion_id": "mrg",
        }.items()
    }
    running = tool == "pause_campaign"
    async with tenant_session(sessions, org) as session:
        for key, name in (("talent_id", "سارا رضایی"), ("other_id", "سارا رضائی")):
            person = ids[key]
            session.add(
                TalentRecord(
                    id=person,
                    tenant_id=org,
                    name_fa=name,
                    headline="حسابدار ارشد",
                    location="tehran",
                    skills=["حسابداری"],
                    primary_source="cv_upload",
                    primary_basis="explicit_consent",
                )
            )
        await session.flush()
        for person in (ids["talent_id"], ids["other_id"]):
            session.add(
                Provenance(
                    id=new_id("prv"),
                    tenant_id=org,
                    talent_id=person,
                    source_type="cv_upload",
                    lawful_basis="explicit_consent",
                    collected_at=datetime.now(UTC) - timedelta(days=5),
                )
            )
            address = f"{person.lower()}@candidate.test"
            session.add(
                ContactPoint(
                    id=new_id("cpt"),
                    tenant_id=org,
                    talent_id=person,
                    type="email",
                    value_encrypted=ContactCipher.from_b64(KEY).encrypt(org, address),
                    value_hash=secrets.token_hex(32),
                    masked="s***@candidate.test",
                )
            )
            session.add(
                Contactability(
                    tenant_id=org,
                    talent_id=person,
                    channel="email",
                    state="allowed",
                    reason="consent",
                )
            )
        session.add(Pool(id=ids["pool_id"], tenant_id=org, name=f"مخزن {mark}", owner_id=OWNER))
        session.add(Tag(id=ids["tag_id"], tenant_id=org, name=f"برچسب {mark}"))
        session.add(
            Sender(
                id=ids["sender_id"],
                tenant_id=org,
                type="domain",
                name="تیم جذب",
                address="jobs@mail.ahanroba.test",
                owner_id=OWNER,
                org_level=True,
            )
        )
        await session.flush()
        session.add(
            PoolMembership(
                tenant_id=org,
                pool_id=ids["pool_id"],
                talent_ref=ids["talent_id"],
            )
        )
        session.add(
            Note(
                id=ids["note_id"],
                tenant_id=org,
                talent_id=ids["talent_id"],
                author_id=OWNER,
                body="تماس گرفتیم.",
            )
        )
        session.add(
            Task(
                id=ids["task_id"],
                tenant_id=org,
                talent_id=ids["talent_id"],
                assignee_id=OWNER,
                kind="call",
                title="تماس دوباره",
            )
        )
        session.add(
            SavedSearch(
                id=ids["saved_id"],
                tenant_id=org,
                owner_id=OWNER,
                name=f"حسابدار {mark}",
                query_text="حسابدار تهران",
            )
        )
        session.add(
            MergeSuggestion(
                id=ids["suggestion_id"],
                tenant_id=org,
                a=ids["talent_id"],
                b=ids["other_id"],
                score=0.9,
            )
        )
        session.add(
            MessageTemplate(
                id=ids["template_id"],
                tenant_id=org,
                name=f"دعوت {mark}",
                kind="outreach",
                channel="email",
                locale="fa",
                subject="فرصت همکاری",
                body=BODY,
                created_by=OWNER,
            )
        )
        session.add(
            SourcingMission(
                id=ids["mission_id"],
                tenant_id=org,
                created_by=OWNER,
                title="حسابدار ارشد تهران",
                brief="حسابدار ارشد با پنج سال سابقه",
                status="shortlist_ready",
                sources=["own"],
                pool_id=ids["pool_id"],
            )
        )
        await session.flush()
        session.add(
            ShortlistItem(
                id=new_id("sli"),
                tenant_id=org,
                mission_id=ids["mission_id"],
                talent_ref=ids["talent_id"],
                rank=1,
                decision="approved",
                decided_by=OWNER,
            )
        )
        session.add(
            Campaign(
                id=ids["campaign_id"],
                tenant_id=org,
                name=f"پیام {mark}",
                goal="outreach",
                role_title="حسابدار ارشد",
                audience_ref={"kind": "talent_ids", "talent_ids": [ids["talent_id"]]},
                sender_id=ids["sender_id"],
                owner_id=OWNER,
                locale="fa",
                status="running" if running else "draft",
            )
        )
        await session.flush()
        session.add(
            CampaignStep(
                id=new_id("stp"),
                tenant_id=org,
                campaign_id=ids["campaign_id"],
                order=1,
                channel="email",
                subject="فرصت همکاری",
                body=BODY,
            )
        )
    return {
        **ids,
        "talent_ref": ids["talent_id"],
        "talent_refs": [ids["talent_id"]],
        "talent_ids": [ids["talent_id"]],
        "tag_ids": [ids["tag_id"]],
        "record_id": ids["campaign_id"],
        "email": f"{mark}@candidate.test",
    }


def table(w: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """The values a schema alone cannot tell, by tool."""
    step = {
        "channel": "email",
        "delay_days": 0,
        "subject": "فرصت همکاری",
        "body": BODY,
        "template_id": None,
        "personalization": True,
    }
    return {
        "update_record": {"city": "کرج"},
        "update_task": {"title": "تماس فردا"},
        "update_pool": {"name": "حسابدارهای تهران"},
        "update_saved_search": {"alert": "weekly"},
        "update_campaign": {"name": "پیام اول"},
        "update_message_template": {"name": "دعوت تازه"},
        "draft_campaign": {"audience": {"kind": "pool", "pool_id": w["pool_id"]}},
        "write_campaign_messages": {"steps": [step]},
        "create_message_template": {"subject": "فرصت همکاری", "body": BODY},
        "add_to_pool": {"pool_id": w["pool_id"], "talent_refs": [w["other_id"]]},
        "set_pool_stage": {"stage": "interested"},
        "start_campaign": {"campaign_id": w["campaign_id"]},
        "import_talent": {
            "profile": {"name": "مینا صادقی", "emails": [w["email"]]},
            "source": {"provider": "linkedin", "url": "https://www.linkedin.com/in/mina"},
        },
        "start_sourcing_mission": {
            "brief": "حسابدار ارشد با پنج سال سابقه در تهران",
            "budget": {"max_ai_cost_toman": 200_000},
            "sources": ["own"],
        },
        "open_person_step": {
            "step": "resume_or_cancel_campaign",
            "record_id": w["campaign_id"],
        },
    }


async def test_every_tool_reaches_its_route_with_valid_values(
    app: FastAPI,
    sessions: async_sessionmaker[AsyncSession],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repeats = Repeats(monkeypatch)
    addresses = Addresses(monkeypatch)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:

        async def rpc(
            agent: str, method: str, params: dict[str, Any], key: str = "every"
        ) -> dict[str, Any]:
            answer = await client.post(
                "/mcp",
                headers={
                    "accept": "application/json, text/event-stream",
                    "authorization": f"Bearer {agent}",
                    "x-resana-org": ORG,
                    "accept-language": "fa",
                    "idempotency-key": f"{key}:{params.get('name')}",
                },
                json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
            )
            assert answer.status_code == 200, answer.text
            return dict(answer.json()["result"])

        async def plain(agent: str, name: str, /, **given: Any) -> dict[str, Any]:
            call = {"name": name, "arguments": given}
            return await rpc(agent, "tools/call", call, secrets.token_hex(8))

        tools = (await rpc("agent", "tools/list", {}))["tools"]
        assert {t["name"] for t in tools} == set(CATALOG)
        assert len(tools) == 68
        for entry in tools:
            action, scope = CATALOG[entry["name"]]
            assert scope.startswith("ahanroba.")
            assert entry["annotations"]["readOnlyHint"] is (action == "read")
            assert entry["annotations"]["openWorldHint"] is (action == "outward")
            assert len(entry["description"]) > 40, entry["name"]
        assert set(ACTIONS) <= set(CATALOG)
        failed: dict[str, str] = {}
        for number, tool in enumerate(tools):
            name = tool["name"]
            if name in NOT_CALLED:
                continue
            w = await world(sessions, name)
            try:
                given = arguments(tool, w, table(w).get(name, {}))
            except NoValueError as exc:
                failed[name] = f"no value for {exc}"
                continue
            agent = f"agent_{number // 40}"
            bare = partial(plain, agent, name)
            if wrong := await addresses(ACTIONS.get(name), "", given, bare):
                failed[f"{name} address"] = wrong
            ask = partial(rpc, agent, "tools/call", {"name": name, "arguments": given})
            result = await ask()
            if result.get("isError"):
                said = str(result["content"][0]["text"])
                if refused({"error": said}) or "Error executing" in said:
                    failed[name] = said[:400]
            elif not tool["annotations"]["readOnlyHint"] and (wrong := await repeats(ask, result)):
                failed[name] = wrong
    assert failed == {}
    assert set(NOT_CALLED) <= {t["name"] for t in tools}


async def test_the_last_mission_of_the_month_is_given_once(
    app: FastAPI, sessions: async_sessionmaker[AsyncSession], monkeypatch: pytest.MonkeyPatch
) -> None:
    async def used() -> int:
        async with tenant_session(sessions, ORG) as session:
            counted = await session.scalar(select(func.count()).select_from(SourcingMission))
        return int(counted or 0)

    before = await used()

    async def plan(*_: Any) -> dict[str, Any]:
        return {"plan": "pro", "entitlements": {"ahanroba:missions_per_month": before + 1}}

    monkeypatch.setattr(Core, "entitlements", plan)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        both = await asyncio.gather(
            *(
                client.post(
                    "/v1/missions",
                    headers={
                        "authorization": f"Bearer {who}",
                        "x-resana-org": ORG,
                        "idempotency-key": secrets.token_hex(16),
                    },
                    json={"brief": brief, "must_have": ["حسابداری"]},
                )
                for who, brief in (("one", "حسابدار ارشد تهران"), ("two", "حسابدار شیراز"))
            )
        )
    assert sorted(r.status_code for r in both) == [201, 402], [r.text for r in both]
    assert await used() == before + 1


async def test_every_person_is_found_by_name_title_or_skill(
    app: FastAPI, sessions: async_sessionmaker[AsyncSession]
) -> None:
    org = f"org_search_{secrets.token_hex(3)}"
    async with tenant_session(sessions, org) as session:
        for n in range(10_000):
            session.add(
                TalentRecord(
                    id=new_id("tal"),
                    tenant_id=org,
                    name_fa="آرش میرزایی‌نژاد" if n == 0 else f"نفر {n}",
                    name_en="Arash Mirzaei" if n == 0 else None,
                    headline="حسابدار ۲ شیفت" if n == 0 else "فروشنده",
                    skills=["اکسل پیشرفته"] if n == 0 else ["فروش"],
                    primary_source="cv_upload",
                    primary_basis="explicit_consent",
                )
            )
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:

        async def ask(**query: Any) -> dict[str, Any]:
            started = time.monotonic()
            answer = await client.get(
                "/v1/talent",
                params=query,
                headers={"authorization": "Bearer one", "x-resana-org": org},
            )
            assert answer.status_code == 200, answer.text
            assert time.monotonic() - started < 1, query
            return dict(answer.json())

        for words in ("ارش", "ميرزايي نژاد", "MIRZA", "حسابدار 2", "پيشرفته آرش"):
            found = await ask(q=words)
            assert found["total"] == len(found["items"]) == 1, words
        every = await ask(limit=30, status="active")
        assert (every["total"], len(every["items"])) == (10_000, 30)
        for strange in ("%", "_", "'; --"):
            assert (await ask(q=strange))["total"] == 0, strange


async def test_workspace_missions(app: FastAPI, sessions: async_sessionmaker[AsyncSession]) -> None:
    await world(sessions, "search_records")
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        found = await client.post(
            "/mcp",
            headers={
                "accept": "application/json, text/event-stream",
                "authorization": "Bearer agent",
                "x-resana-org": ORG,
            },
            json={
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {"name": "search_records", "arguments": {"q": "حسابدار", "limit": 1}},
            },
        )
        assert found.is_success, found.text
        page = found.json()["result"]["structuredContent"]
        assert page["total"] >= 1
        (row,) = page["items"]
        assert row["url"].endswith(f"/missions/{row['id']}")
        assert set(row) == {"id", "title", "kind", "note", "url"}


@pytest.mark.parametrize("kind", ["records", "saved_search_alerts"])
async def test_workspace_capacity_serializes_final_unit_and_sees_renewal(
    kind: str,
    app: FastAPI,
    sessions: async_sessionmaker[AsyncSession],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    records = kind == "records"
    org = "org_quota_" + kind
    key = "ahanroba:" + kind
    cap = 1

    async def plan(*_: Any) -> dict[str, Any]:
        return {
            "product": "ahanroba",
            "org_id": org,
            "plan": "recruiter",
            "status": "active",
            "seats": 3,
            "entitlements": {key: cap},
        }

    monkeypatch.setattr(Core, "entitlements", plan)
    url = "/v1/talent" if records else "/v1/saved-searches"

    def headers(who: str) -> dict[str, str]:
        return {
            "authorization": f"Bearer {who}",
            "x-resana-org": org,
            "idempotency-key": secrets.token_hex(16),
        }

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:

        async def create(who: str) -> Any:
            payload = (
                {
                    "name_en": "Synthetic " + who,
                    "provenance": {"lawful_basis": "unknown", "evidence_ref": "private fixture"},
                }
                if records
                else {"name": "Synthetic " + who, "alert": "daily"}
            )
            return await client.post(url, json=payload, headers=headers(who))

        results = await asyncio.gather(create("one"), create("two"))
        assert sorted(r.status_code for r in results) == [201, 402], [r.text for r in results]
        cap = 0
        assert (await create("at-expiry")).status_code == 402
        assert (await client.get(url, headers=headers("one"))).status_code == 200
        cap = 2
        assert (await create("renewed")).status_code == 201
        assert (await create("at-ceiling")).status_code == 402
        if not records:
            result = await client.post(
                url, json={"name": "No alert", "alert": "none"}, headers=headers("one")
            )
            assert result.status_code == 201
            denied = await client.patch(
                url + "/" + result.json()["id"], json={"alert": "daily"}, headers=headers("one")
            )
            assert denied.status_code == 402


async def test_queued_email_reserves_capacity_until_receipt_or_rejection(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    ids = await world(sessions, "reserved")

    async def contract(*_: Any) -> dict[str, Any]:
        return {
            "status": "active",
            "plan": "recruiter",
            "product": "ahanroba",
            "entitlements": {
                "ahanroba:active_campaigns": 100000,
                "ahanroba:campaign_emails_per_month": 1,
            },
        }

    services = SimpleNamespace(platform=SimpleNamespace(entitlements=contract))
    async with tenant_session(sessions, ORG) as session:
        campaign = await session.get(Campaign, ids["campaign_id"])
        assert campaign is not None
        campaign.status = "pending_approval"
        item = Enrollment(
            id=new_id("enr"),
            tenant_id=ORG,
            campaign_id=campaign.id,
            talent_id=ids["talent_id"],
            channel="email",
            state="queued",
        )
        session.add(item)
        await session.flush()
        assert await pending_emails(session, ORG, include_campaign=campaign.id) >= 1
        with pytest.raises(Problem) as refused:
            await check_capacity(cast(Any, services), session, ORG, "another", planned=1)
        assert refused.value.status == 402
        before = await pending_emails(session, ORG)
        campaign.status = "draft"
        await session.flush()
        assert await pending_emails(session, ORG) == before - 1
        campaign.status = "running"
        item.state = "active"
        session.add(
            OutboundMessage(
                id=new_id("msg"),
                tenant_id=ORG,
                campaign_id=campaign.id,
                enrollment_id=item.id,
                step=1,
                channel="email",
                kind="campaign",
                status="delivered",
            )
        )
        await session.flush()
        assert await pending_emails(session, ORG) == before - 1
        with pytest.raises(Problem) as sent:
            await check_capacity(cast(Any, services), session, ORG, "another", planned=1)
        assert sent.value.status == 402
