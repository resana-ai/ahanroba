import asyncio
import json
from collections.abc import AsyncIterator, Iterator
from types import SimpleNamespace
from typing import Any

import httpx
import pytest
from fastapi import FastAPI
from jsonschema import Draft202012Validator
from sqlalchemy.ext.asyncio import AsyncSession

from ahanroba_api import problems
from ahanroba_api.api.deps import Limited
from ahanroba_api.api.v1 import assist as assist_api
from ahanroba_api.context import tenant_db
from ahanroba_api.domain import assist as rules
from ahanroba_api.services import assist as assist_svc
from ahanroba_common import ratelimit
from ahanroba_common.errors import Problem, install_problem_handlers
from ahanroba_common.platform import CoreError, CoreUnavailable
from ahanroba_common.textguard import TextGuard

pytestmark = pytest.mark.anyio

ASSIST = "/v1/ai/assist"
CLASSIFY = "/v1/ai/classify"
SCOPE = "ahanroba.talent:read"
POOL: dict[str, Any] = {
    "pool": "Backend engineers",
    "people": 37,
    "contacted": 12,
    "replied": 4,
    "paused": False,
    "owner": "sara.rezaei@diginow.example",
    "phone": "09121234567",
    "stages": [{"name": "Interested", "count": 3}, {"name": "Not now", "count": 1}],
}
LABELS = [
    {"value": "warm", "description": "people are answering"},
    {"value": "cold", "description": "few answers"},
]


def answer(headline: str, **fields: Any) -> dict[str, Any]:
    return {
        "headline": headline,
        "points": [],
        "label": "",
        "confidence": 0,
        "rationale": "",
        "actions": [],
        "draft": "",
        **fields,
    }


def ask(task: str = "summarize", **fields: Any) -> dict[str, Any]:
    return {"surface": "pool", "task": task, "title": "Talent pool", "context": POOL, **fields}


class Pipe:
    def __init__(self, data: dict[str, Any]) -> None:
        self.data = data
        self.out: list[Any] = []

    def incrby(self, key: str, cost: int) -> Pipe:
        self.data[key] = int(self.data.get(key, 0)) + cost
        self.out.append(self.data[key])
        return self

    def expire(self, key: str, seconds: int) -> Pipe:
        self.out.append(True)
        return self

    async def execute(self) -> list[Any]:
        return self.out


class Redis:
    def __init__(self) -> None:
        self.data: dict[str, Any] = {}

    async def get(self, key: str) -> Any:
        value = self.data.get(key)
        return value.encode() if isinstance(value, str) else value

    async def set(self, key: str, value: Any, ex: int | None = None) -> None:
        self.data[key] = value

    def pipeline(self) -> Pipe:
        return Pipe(self.data)


class Platform:
    def __init__(self) -> None:
        self.replies: list[Any] = []
        self.calls: list[dict[str, Any]] = []
        self.members = {
            ("usr_sara", "org_a"): "recruiter",
            ("usr_amir", "org_a"): "viewer",
            ("usr_parisa", "org_b"): "owner",
        }

    async def authz_check(self, user_id: str, org_id: str) -> dict[str, Any]:
        role = self.members.get((user_id, org_id))
        return {"allowed": role is not None, "role": role}

    async def chat(
        self, prompt_id: str, variables: dict[str, Any], *, org_id: str | None, locale: str
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        self.calls.append(
            {"prompt_id": prompt_id, "variables": variables, "org_id": org_id, "locale": locale}
        )
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        if reply == "slow":
            await asyncio.sleep(5)
        return reply, {"model": "scripted-model", "usage": {}}


class Verifier:
    async def verify(self, token: str) -> dict[str, Any]:
        name, _, scope = token.partition("/")
        if not name:
            raise Problem(401, "invalid-token")
        return {"sub": f"usr_{name}", "scope": SCOPE if scope != "none" else "other:read"}


class Lines:
    def __init__(self) -> None:
        self.seen: list[dict[str, Any]] = []

    def info(self, event: str, **fields: Any) -> None:
        self.seen.append({"event": event, **fields})


class World:
    def __init__(self) -> None:
        self.platform = Platform()
        self.redis = Redis()
        self.audits: list[Any] = []
        self.lines = Lines()
        self.services = SimpleNamespace(
            settings=SimpleNamespace(assist_deadline_s=5.0, authz_cache_s=60),
            redis=self.redis,
            platform=self.platform,
            user_verifier=Verifier(),
        )
        self.app = FastAPI()
        problems.register()
        install_problem_handlers(self.app)
        self.app.state.services = self.services
        self.app.include_router(assist_api.router, prefix="/v1", dependencies=[Limited])
        audits = self.audits

        async def session() -> AsyncIterator[AsyncSession]:
            async with AsyncSession() as db:
                yield db
                audits.extend(db.new)

        self.app.dependency_overrides[tenant_db] = session

    def client(self, who: str = "sara", org: str | None = "org_a") -> httpx.AsyncClient:
        headers = {"Authorization": f"Bearer {who}"}
        if org:
            headers["X-Resana-Org"] = org
        return httpx.AsyncClient(
            transport=httpx.ASGITransport(app=self.app), base_url="http://test", headers=headers
        )


@pytest.fixture
def world(monkeypatch: pytest.MonkeyPatch) -> Iterator[World]:
    made = World()
    monkeypatch.setattr(assist_svc, "log", made.lines)
    ratelimit.configure({})
    yield made
    ratelimit.configure({})


async def test_a_page_gets_a_summary_grounded_in_what_it_shows(world: World) -> None:
    world.platform.replies = [
        answer(
            "4 of the 12 people contacted have replied.",
            points=[
                {"text": "Good: 3 people are interested.", "tone": "good"},
                {"text": "Replies took 21 days on average.", "tone": "risk"},
                {"text": "Ask [EMAIL_1] or call [PHONE_2] about the 37 people.", "tone": "loud"},
            ],
            label="warm",
            confidence=0.9,
            rationale="looks fine",
            actions=[
                {"label": "Nudge the rest", "prompt": "Remind the 12 people who were contacted"},
                {"label": "Add 500 people", "prompt": "Import 500 more people"},
            ],
            draft="not asked for",
        ),
        answer("A fresh look: 37 people are in this pool."),
    ]
    async with world.client() as api:
        body = ask(product="kadr", instruction="Where do we stand?")
        first = await api.post(ASSIST, json=body)
        assert first.status_code == 200, first.text
        out = first.json()
        assert out["task"] == "summarize"
        assert out["headline"] == "4 of the 12 people contacted have replied."
        assert out["points"] == [
            {"text": "3 people are interested.", "tone": "good"},
            {
                "text": "Ask sara.rezaei@diginow.example or call 09121234567 about the 37 people.",
                "tone": "neutral",
            },
        ]
        assert (out["label"], out["draft"]) == (None, None)
        assert out["actions"] == [
            {"label": "Nudge the rest", "prompt": "Remind the 12 people who were contacted"}
        ]
        assert (out["source"], out["model"], out["cached"]) == ("model", "scripted-model", False)
        assert out["generated_at"].endswith("+00:00")
        call = world.platform.calls[0]
        assert call["prompt_id"] == "prompts/ahanroba/page_assistant"
        assert (call["org_id"], call["locale"]) == ("org_a", "en")
        sent = call["variables"]
        assert "sara.rezaei@diginow.example" not in sent["context"]
        assert "09121234567" not in sent["context"]
        assert "[EMAIL_1]" in sent["context"]
        assert "[PHONE_2]" in sent["context"]
        assert (sent["surface"], sent["task"], sent["title"]) == (
            "pool",
            "summarize",
            "Talent pool",
        )
        assert sent["instruction"] == "Where do we stand?"
        assert (sent["labels"], sent["repair"]) == ("", "")

        again = await api.post(ASSIST, json=body)
        assert again.json() == {**out, "cached": True}
        assert len(world.platform.calls) == 1
        fresh = await api.post(ASSIST, json={**body, "refresh": True})
        assert fresh.json()["headline"] == "A fresh look: 37 people are in this pool."
        assert len(world.platform.calls) == 2
    assert [(a.action, a.tenant_id, a.actor_id, a.target) for a in world.audits] == [
        ("ai.assist", "org_a", "usr_sara", None),
        ("ai.assist", "org_a", "usr_sara", None),
    ]
    assert world.audits[0].meta == {
        "product": "ahanroba",
        "surface": "pool",
        "task": "summarize",
        "source": "model",
    }
    assert world.lines.seen == []


async def test_every_task_answers_in_its_own_shape(world: World) -> None:
    world.platform.replies = [
        answer(
            "This pool is warm.",
            label="warm",
            confidence=1.7,
            rationale="4 of 12 people replied.",
        ),
        answer("Something else.", label="hot", confidence=0.8, rationale="x"),
        answer(
            "Write to the people who have not replied.",
            points=[{"text": "12 people were contacted.", "tone": "warn"}],
            actions=[{"label": "Follow up", "prompt": "Write to the 12 people in Ahanroba"}],
        ),
        answer("این استخر ۳۷ نفر دارد.", points=[{"text": "۴ نفر پاسخ داده‌اند", "tone": "x"}]),
        answer("A note", draft="Hi,\n\nWe have 37 people in the pool and 4 replies.\n\nThanks"),
    ]
    async with world.client() as api:
        verdict = (await api.post(ASSIST, json=ask("classify", labels=LABELS))).json()
        assert verdict["label"] == {
            "value": "warm",
            "confidence": 1.0,
            "rationale": "4 of 12 people replied.",
        }
        assert "- cold: few answers" in world.platform.calls[0]["variables"]["labels"]
        unknown = await api.post(ASSIST, json=ask("classify", labels=LABELS, refresh=True))
        assert (unknown.json()["label"], unknown.json()["source"]) == (None, "model")
        suggested = (await api.post(ASSIST, json=ask("suggest"))).json()
        assert suggested["points"] == [{"text": "12 people were contacted.", "tone": "warn"}]
        assert suggested["actions"][0]["label"] == "Follow up"
        explained = (await api.post(ASSIST, json=ask("explain", locale="fa"))).json()
        assert explained["points"] == [{"text": "۴ نفر پاسخ داده‌اند", "tone": "neutral"}]
        assert world.platform.calls[3]["locale"] == "fa"
        drafted = (await api.post(ASSIST, json=ask("draft", instruction="A note"))).json()
        assert drafted["draft"].startswith("Hi,\n\nWe have 37 people")
        assert drafted["label"] is None
    assert len(world.platform.calls) == 5


async def test_a_request_is_checked_before_any_model_is_asked(world: World) -> None:
    async with world.client() as api:
        big = await api.post(ASSIST, json=ask(context={"page_text": "x" * 16_001}))
        assert big.status_code == 413
        assert big.headers["content-type"].startswith("application/problem+json")
        assert big.json()["type"].endswith("/payload-too-large")
        unlabeled = await api.post(ASSIST, json=ask("classify"))
        assert unlabeled.status_code == 422
        assert unlabeled.headers["content-type"].startswith("application/problem+json")
        twice = [LABELS[0], LABELS[0]]
        assert (await api.post(ASSIST, json=ask("classify", labels=twice))).status_code == 422
        for wrong in (
            ask(surface="Pool Page"),
            ask("translate"),
            ask("classify", labels=LABELS[:1]),
            ask(title="t" * 201),
            ask(context="not an object"),
        ):
            assert (await api.post(ASSIST, json=wrong)).status_code == 422, wrong
        same_ids = {
            "surface": "inbox",
            "labels": LABELS,
            "items": [{"id": "a", "text": "one"}, {"id": "a", "text": "two"}],
        }
        assert (await api.post(CLASSIFY, json=same_ids)).status_code == 422
        too_many = {**same_ids, "items": [{"id": str(n), "text": "t"} for n in range(26)]}
        assert (await api.post(CLASSIFY, json=too_many)).status_code == 422
    async with world.client("sara", org=None) as api:
        assert (await api.post(ASSIST, json=ask())).status_code == 400
    async with world.client("sara/none") as api:
        assert (await api.post(ASSIST, json=ask())).status_code == 403
    async with world.client("parisa", org="org_a") as api:
        assert (await api.post(ASSIST, json=ask())).status_code == 403
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=world.app), base_url="http://test"
    ) as anonymous:
        assert (await anonymous.post(ASSIST, json=ask())).status_code == 401
    assert world.platform.calls == []
    assert world.audits == []


@pytest.mark.parametrize(
    ("status", "reason"),
    [
        (402, "provider_rejected"),
        (403, "provider_rejected"),
        (429, "rate_limited"),
        (503, "unavailable"),
        (502, "other"),
    ],
)
async def test_fallback_identifies_the_stop_without_vendor_details(
    world: World, status: int, reason: str
) -> None:
    world.platform.replies = [CoreError(status, {"detail": "PRIVATE_SENTINEL"})]
    async with world.client() as api:
        response = await api.post(ASSIST, json=ask())
    assert response.status_code == 200
    assert response.json()["source"] == "rules"
    assert response.json()["stop_reason"] == reason
    assert "PRIVATE_SENTINEL" not in response.text + str(world.lines.seen)
    assert len(world.platform.calls) == 1


async def test_the_page_still_gets_an_answer_when_the_model_does_not(world: World) -> None:
    rules_answer = {
        "task": "summarize",
        "headline": "Talent pool",
        "points": [
            {"text": "Pool: Backend engineers", "tone": "neutral"},
            {"text": "People: 37", "tone": "neutral"},
            {"text": "Contacted: 12", "tone": "neutral"},
            {"text": "Replied: 4", "tone": "neutral"},
            {"text": "Paused: no", "tone": "neutral"},
        ],
        "label": None,
        "actions": [],
        "draft": None,
        "source": "rules",
        "stop_reason": "unavailable",
        "model": None,
        "cached": False,
    }
    world.platform.replies = [
        CoreUnavailable("core is down"),
        CoreUnavailable("still down"),
        CoreError(502, {"detail": "invalid output"}),
        CoreError(429, {"detail": "budget"}),
        answer(""),
        answer("We lost 41 people this week."),
        answer("", points=[{"text": "37 people", "tone": "good"}]),
        answer("37 people are in the pool."),
        "slow",
        "slow",
    ]
    async with world.client() as api:
        down = await api.post(ASSIST, json=ask())
        assert down.status_code == 200, down.text
        assert {k: v for k, v in down.json().items() if k != "generated_at"} == rules_answer
        assert (await api.post(ASSIST, json=ask())).json()["cached"] is False
        assert len(world.platform.calls) == 2
        for note in ("rejected", "over budget"):
            res = await api.post(ASSIST, json=ask(instruction=note))
            assert (res.status_code, res.json()["source"]) == (200, "rules")
        untitled = await api.post(ASSIST, json=ask(title=None, surface="new-list", locale="fa"))
        assert untitled.json()["headline"] == "New list"
        assert untitled.json()["points"][4] == {"text": "Paused: خیر", "tone": "neutral"}
        assert len(world.platform.calls) == 6
        assert world.platform.calls[5]["variables"]["repair"] == "the headline is empty"
        repaired = await api.post(ASSIST, json=ask(instruction="second"))
        assert (repaired.json()["source"], repaired.json()["headline"]) == (
            "model",
            "37 people are in the pool.",
        )
        world.services.settings.assist_deadline_s = 0.1
        late = await api.post(ASSIST, json=ask(instruction="third"))
        assert (late.status_code, late.json()["source"]) == (200, "rules")
        batch = await api.post(
            CLASSIFY,
            json={
                "surface": "inbox",
                "labels": LABELS,
                "items": [{"id": "m1", "text": "one"}, {"id": "m2", "text": "two"}],
            },
        )
        assert batch.status_code == 200
        assert batch.json() == {
            "items": [
                {"id": "m1", "label": None, "confidence": 0.0, "rationale": ""},
                {"id": "m2", "label": None, "confidence": 0.0, "rationale": ""},
            ],
            "source": "rules",
            "stop_reason": "unavailable",
            "model": None,
            "cached": False,
        }
    assert [(line["kind"], line["reason"], line["model_calls"]) for line in world.lines.seen] == [
        ("assist", "unavailable", 0),
        ("assist", "unavailable", 0),
        ("assist", "invalid", 0),
        ("assist", "budget", 0),
        ("assist", "number_check", 2),
        ("assist", "timeout", 0),
        ("classify", "timeout", 0),
    ]
    assert "Backend" not in str(world.lines.seen)
    assert [a.meta["source"] for a in world.audits].count("rules") == 7


async def test_answers_are_kept_per_person_and_per_company(world: World) -> None:
    world.platform.replies = [
        answer("For Sara: 37 people."),
        answer("For another company: 37 people."),
        answer("For Amir: 37 people."),
    ]
    body = ask(instruction="Whose answer is this?")
    async with (
        world.client("sara") as mine,
        world.client("parisa", org="org_b") as theirs,
        world.client("amir") as colleague,
    ):
        assert (await mine.post(ASSIST, json=body)).json()["headline"] == "For Sara: 37 people."
        other = await theirs.post(ASSIST, json=body)
        assert (other.json()["headline"], other.json()["cached"]) == (
            "For another company: 37 people.",
            False,
        )
        third = (await colleague.post(ASSIST, json=body)).json()
        assert (third["headline"], third["cached"]) == ("For Amir: 37 people.", False)
        assert (await mine.post(ASSIST, json=body)).json()["cached"] is True
        assert (await theirs.post(ASSIST, json=body)).json()["headline"].startswith("For another")
    assert [call["org_id"] for call in world.platform.calls] == ["org_a", "org_b", "org_a"]


async def test_a_person_can_only_ask_so_often(world: World) -> None:
    ratelimit.configure({"ai-assist": (2, 60)})
    world.platform.replies = [answer("One."), answer("Two."), answer("Three.")]
    async with world.client() as api:
        codes = [
            (await api.post(ASSIST, json=ask(instruction=f"question {n}"))).status_code
            for n in range(3)
        ]
        assert codes == [200, 200, 429]
        limited = await api.post(ASSIST, json=ask(instruction="question 0"))
        assert limited.status_code == 429
        assert limited.headers["content-type"].startswith("application/problem+json")
        assert int(limited.headers["retry-after"]) >= 1
        assert limited.json()["type"].endswith("/rate-limited")
    async with world.client("amir") as other:
        assert (await other.post(ASSIST, json=ask(instruction="mine"))).status_code == 200
    assert len(world.platform.calls) == 3


async def test_batch_contract_matches_nested_fields_and_storable_text(world: World) -> None:
    world.app.add_middleware(TextGuard)
    spec = world.app.openapi()
    content = spec["paths"][CLASSIFY]["post"]["requestBody"]["content"]
    contract = Draft202012Validator(
        {**content["application/json"]["schema"], "components": spec["components"]}
    )
    item = {"id": "reply", "text": "پیام\nممنون 👋"}
    body = {"surface": "inbox", "labels": LABELS, "items": [item]}
    contract.validate(body)
    contract.validate({**body, "product": None, "instruction": None})
    async with world.client() as api:
        for invalid in (
            {**body, "extra": True},
            {**body, "items": [{**item, "extra": True}]},
            {**body, "labels": [{**LABELS[0], "extra": True}, LABELS[1]]},
            {**body, "product": "test\x00"},
            {**body, "instruction": "sort\ud800"},
            {**body, "items": [{**item, "id": "id\x00"}]},
            {**body, "items": [{**item, "text": "message\udfff"}]},
            {**body, "labels": [{"value": "yes\x00"}, LABELS[1]]},
            {**body, "labels": [{**LABELS[0], "description": "\ud800"}, LABELS[1]]},
        ):
            assert not contract.is_valid(invalid)
            response = await api.post(
                CLASSIFY,
                content=json.dumps(invalid),
                headers={"Content-Type": "application/json"},
            )
            assert response.status_code == 422
        # Equal keys with different text need an application-level uniqueness check.
        repeated = [LABELS[0], {**LABELS[0], "description": "another meaning"}]
        assert (await api.post(CLASSIFY, json={**body, "labels": repeated})).status_code == 422
        items = [item, {**item, "text": "another reply"}]
        assert (await api.post(CLASSIFY, json={**body, "items": items})).status_code == 422
        assert world.platform.calls == []
        assert world.audits == []
        decision = {"n": 1, "label": "warm", "confidence": 0.8, "rationale": ""}
        world.platform.replies = [{"items": [decision]}]
        accepted = await api.post(CLASSIFY, json=body)
        assert accepted.status_code == 200
        assert accepted.json()["items"][0]["label"] == "warm"
        assert len(world.platform.calls) == 1


async def test_a_batch_of_texts_is_sorted_in_one_call(world: World) -> None:
    labels = [
        {"value": "interested", "description": "wants to talk"},
        {"value": "not_now", "description": "maybe later"},
        {"value": "thanks", "description": ""},
    ]
    items = [
        {"id": "msg_1", "text": "Yes, call me on 09121234567."},
        {"id": "msg_2", "text": "Not for the next 3 months."},
        {"id": "msg_3", "text": "Thank you!"},
    ]
    world.platform.replies = [
        {
            "items": [
                {"n": 3, "label": "thanks", "confidence": 0.99, "rationale": "Says thanks."},
                {
                    "n": 1,
                    "label": "interested",
                    "confidence": 0.8,
                    "rationale": "Asks for a call on [PHONE_1].",
                },
                {"n": 2, "label": "later", "confidence": 0.9, "rationale": "3 months and 2 days."},
                {"n": 9, "label": "thanks", "confidence": 1, "rationale": "not asked"},
            ]
        },
        {"items": [{"n": 2, "label": "not_now", "confidence": 0.7, "rationale": ""}]},
        {"items": [{"n": 2, "label": "not_now", "confidence": 0.6, "rationale": "3 months"}]},
    ]
    async with world.client() as api:
        body = {"product": "pazira", "surface": "inbox", "labels": labels, "items": items}
        first = await api.post(CLASSIFY, json=body)
        assert first.status_code == 200, first.text
        assert first.json() == {
            "items": [
                {
                    "id": "msg_1",
                    "label": "interested",
                    "confidence": 0.8,
                    "rationale": "Asks for a call on 09121234567.",
                },
                {"id": "msg_2", "label": None, "confidence": 0.0, "rationale": ""},
                {"id": "msg_3", "label": "thanks", "confidence": 0.99, "rationale": "Says thanks."},
            ],
            "source": "model",
            "stop_reason": None,
            "model": "scripted-model",
            "cached": False,
        }
        call = world.platform.calls[0]
        assert call["prompt_id"] == "prompts/ahanroba/item_sorter"
        assert "1. Yes, call me on [PHONE_1]." in call["variables"]["items"]
        assert "- thanks: no description" in call["variables"]["labels"]
        assert "msg_1" not in str(call["variables"])
        assert (await api.post(CLASSIFY, json=body)).json()["cached"] is True
        assert len(world.platform.calls) == 1
        partial = await api.post(CLASSIFY, json={**body, "instruction": "Sort the inbox"})
        assert [i["label"] for i in partial.json()["items"]] == [None, "not_now", None]
        assert partial.json()["items"][1]["rationale"] == "3 months"
        assert partial.json()["source"] == "model"
        assert len(world.platform.calls) == 3
        assert world.platform.calls[2]["variables"]["repair"].startswith("2 of the 3 items")
    assert [(a.action, a.meta) for a in world.audits] == [
        (
            "ai.classify",
            {"product": "ahanroba", "surface": "inbox", "task": "classify", "source": "model"},
        )
    ] * 2


def test_numbers_are_compared_by_value_and_only_shown_ones_pass() -> None:
    assert rules.numbers_in("1,200 and 12.50 and 06") == {"1200", "12.5", "6"}
    assert rules.numbers_in("۳۷ نفر، ۱٬۲۰۰ تومان و ۴٫۵ امتیاز") == {"37", "1200", "4.5"}
    allowed = rules.grounds({"rate": 0.42, "rows": [1, 2, 3], "budget": "1,200,000"}, "Roles")
    assert rules.supported("42% of 3 rows, budget 1,200,000", allowed)
    assert not rules.supported("43%", allowed)
    one = rules.fingerprint("assist", {"b": 1, "a": {"y": 2, "x": 1}, "refresh": False})
    assert one == rules.fingerprint("assist", {"a": {"x": 1, "y": 2}, "b": 1, "refresh": True})
    assert one != rules.fingerprint("classify", {"a": {"x": 1, "y": 2}, "b": 1})


def test_ai_lists_document_distinct_labels_and_item_ids() -> None:
    from ahanroba_api.schemas.assist import AssistIn, SortIn

    optional = AssistIn.model_json_schema()["properties"]["labels"]["anyOf"]
    labels = next(shape for shape in optional if shape.get("type") == "array")
    batch = SortIn.model_json_schema()["properties"]
    for field in (labels, batch["labels"], batch["items"]):
        assert field["uniqueItems"] is True
        assert "distinct" in field["description"].lower()
