import base64
import json

import httpx
import pytest

from ahanroba_api.domain.org_settings import OrgSettings
from ahanroba_api.models import TalentRecord
from ahanroba_api.services import captured, hub
from ahanroba_api.settings import Settings
from ahanroba_common.errors import Problem

pytestmark = pytest.mark.anyio

TOKEN_URL = "http://core.localhost:8080/oauth/token"
ACTION = "http://core.localhost:8080/platform/v1/integrations/providers/github/actions/signals"


def settings(**extra: object) -> Settings:
    return Settings.model_validate(
        {
            "platform_client_secret": "x",
            "sending_domain": "mail.ahanroba.test",
            "contact_master_key": "a" * 44,
            "contact_hash_key": "b" * 48,
            "s3_access_key": "s3",
            "s3_secret_key": "s3-secret",
            "ecosystem_token_url": TOKEN_URL,
            "ecosystem_client_secret": "ahanroba-api-dev-secret",
            **extra,
        }
    )


def linked() -> OrgSettings:
    return OrgSettings(kadr_org_id="org_kadr_1")


def test_the_hub_is_reached_only_with_the_stack_and_the_org_link() -> None:
    assert hub.link(settings(), OrgSettings()) is None
    assert hub.link(settings(ecosystem_token_url=None), linked()) is None
    assert hub.link(settings(ecosystem_client_secret=""), linked()) is None
    target = hub.link(settings(), linked())
    assert target is not None
    assert target.api_url == "http://core.localhost:8080/platform/v1"
    assert target.org_id == "org_kadr_1"
    assert target.client_id == "ahanroba-api"


async def test_a_connected_service_is_called_for_the_linked_org_with_a_platform_token() -> None:
    hub._tokens.clear()
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        if str(request.url) == TOKEN_URL:
            form = dict(x.split("=") for x in request.content.decode().split("&"))
            assert form == {"grant_type": "client_credentials", "scope": "platform"}
            basic = base64.b64decode(request.headers["authorization"].split()[1]).decode()
            assert basic == "ahanroba-api:ahanroba-api-dev-secret"
            return httpx.Response(200, json={"access_token": "svc", "expires_in": 600})
        assert str(request.url) == ACTION
        assert request.headers["authorization"] == "Bearer svc"
        assert request.headers["x-resana-org"] == "org_kadr_1"
        assert request.headers["idempotency-key"] == "talent:tal_1:github:sara"
        assert json.loads(request.content) == {"arguments": {"username": "sara"}}
        return httpx.Response(
            200,
            json={
                "connection_id": "conn_1",
                "provider": "github",
                "result": {"login": "sara", "stars": 12},
            },
        )

    target = hub.link(settings(), linked())
    assert target is not None
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        client = hub.HubClient(target, http)
        found = await client.call(
            "github", "signals", {"username": "sara"}, key="talent:tal_1:github:sara"
        )
        again = await client.call(
            "github", "signals", {"username": "sara"}, key="talent:tal_1:github:sara"
        )
    assert found == {"login": "sara", "stars": 12}
    assert again == found
    assert [str(r.url) for r in seen] == [TOKEN_URL, ACTION, ACTION]


@pytest.mark.parametrize("status", [404, 409, 422, 429, 503])
async def test_a_service_that_is_not_there_or_refuses_is_nothing_to_do(status: int) -> None:
    hub._tokens.clear()

    def handler(request: httpx.Request) -> httpx.Response:
        if str(request.url) == TOKEN_URL:
            return httpx.Response(200, json={"access_token": "svc", "expires_in": 600})
        return httpx.Response(status, json={"code": "CORE_NO_CONNECTION"})

    target = hub.link(settings(), linked())
    assert target is not None
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        assert await hub.HubClient(target, http).call("github", "signals", {}) is None


async def test_a_refused_token_or_a_dead_core_is_nothing_to_do() -> None:
    hub._tokens.clear()

    def refuse(request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"error": "invalid_client"})

    def down(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("no route")

    target = hub.link(settings(), linked())
    assert target is not None
    for handler in (refuse, down):
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
            assert await hub.HubClient(target, http).call("github", "signals", {}) is None
    assert hub._tokens == {}

    calls: list[str] = []

    def stale(request: httpx.Request) -> httpx.Response:
        calls.append(str(request.url))
        if str(request.url) == TOKEN_URL:
            return httpx.Response(200, json={"access_token": "old", "expires_in": 600})
        return httpx.Response(401, json={"code": "CORE_INVALID_TOKEN"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(stale)) as http:
        assert await hub.HubClient(target, http).call("github", "signals", {}) is None
    assert hub._tokens == {}
    assert await hub.call(settings(), OrgSettings(), "github", "signals", {}) is None


def test_a_page_is_kept_in_one_spelling() -> None:
    assert captured.page_url(" https://WWW.LinkedIn.com/in/sara/#about ") == (
        "https://www.linkedin.com/in/sara"
    )
    assert captured.page_url("https://quera.org/profile/x?tab=1") == (
        "https://quera.org/profile/x?tab=1"
    )
    assert captured.page_url("http://example.org") == "http://example.org/"
    assert captured.page_url("https://github.com:8443/sara/") == "https://github.com:8443/sara"
    assert captured.page_url("https://ir.linkedin.com/in/sara/?trk=search") == (
        "https://www.linkedin.com/in/sara"
    )
    assert captured.page_url("https://twitter.com/Sara_dev/?s=20") == "https://x.com/sara_dev"
    assert captured.page_url("https://www.x.com/Sara_dev#posts") == "https://x.com/sara_dev"
    for bad in (
        "javascript:alert(1)",
        "ftp://x.org/a",
        "not a url",
        "https:///nohost",
        "https://x.com:no/",
    ):
        with pytest.raises(Problem):
            captured.page_url(bad)


def test_a_github_account_is_found_among_the_links() -> None:
    assert captured.github_login(["https://www.linkedin.com/in/sara"]) is None
    assert captured.github_login(["https://github.com/sara-dev"]) == "sara-dev"
    assert captured.github_login(["https://www.github.com/sara-dev"]) == "sara-dev"
    assert captured.github_login(["https://github.com/sara-dev/ledger"]) is None
    assert captured.github_login(["https://github.com/orgs"]) is None
    assert captured.github_login(["https://gist.github.com/sara"]) is None
    assert captured.github_login(
        ["https://quera.org/u/1", "https://github.com/first", "https://github.com/second"]
    ) == ("first")


def test_public_github_work_becomes_skills_once() -> None:
    record = TalentRecord(id="tal_1", skills=["sql"], field_provenance={"*": "linkedin"})
    found = {
        "login": "sara-dev",
        "languages": [
            {"name": "Go", "repositories": 2},
            {"name": "Python", "repositories": 1},
            {"repositories": 9},
            "junk",
        ],
        "stars": 165,
        "repositories": 4,
        "last_push": "2026-11-01",
    }
    signals = captured.apply_github(record, "sara-dev", found)
    assert signals == {
        "login": "sara-dev",
        "languages": ["Go", "Python"],
        "stars": 165,
        "repositories": 4,
        "last_push": "2026-11-01",
    }
    assert set(record.skills) >= {"sql"}
    assert len(record.skills) == 3
    assert record.field_provenance == {"*": "linkedin", "skills": "github"}
    captured.apply_github(record, "sara-dev", found)
    assert len(record.skills) == 3
    empty = captured.apply_github(TalentRecord(id="tal_2"), "nobody", {})
    assert empty["languages"] == []
    assert empty["stars"] == 0


def test_only_a_page_of_one_person_matches_two_records() -> None:
    assert captured.personal("https://github.com/sara-dev")
    assert captured.personal("https://www.linkedin.com/in/sara")
    assert captured.personal("https://ir.linkedin.com/in/sara")
    assert captured.personal("https://x.com/Sara_dev")
    assert not captured.personal("https://x.com/Sara_dev/status/123")
    assert not captured.personal("https://x.com/home")
    assert not captured.personal("https://notlinkedin.com/in/sara")
    assert captured.personal("https://quera.org/profile/sara")
    assert not captured.personal("https://github.com/sara-dev/ledger")
    assert not captured.personal("https://www.linkedin.com/company/diginow")
    assert not captured.personal("https://diginow.example/team")
    assert not captured.personal("https://quera.org/college")


async def test_the_tool_hands_the_profile_over_and_answers_without_contacts(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from contextlib import asynccontextmanager
    from types import SimpleNamespace
    from typing import Any

    from ahanroba_api.mcp import server as mcp_server

    taken: dict[str, Any] = {}
    ledger: list[tuple[str, str | None, dict[str, Any]]] = []
    fake = SimpleNamespace(
        services=SimpleNamespace(settings=SimpleNamespace(public_url="https://app.ahanroba.test/")),
        session=None,
        org_id="org_1",
        user_id="usr_1",
    )

    @asynccontextmanager
    async def tool_ctx(*args: Any, **kwargs: Any) -> Any:
        taken["scope"] = args[2]
        yield fake

    async def capture(ctx: Any, **fields: Any) -> captured.Captured:
        taken["fields"] = fields
        return captured.Captured("tal_9", True, None, True, {"login": "sara", "stars": 3})

    def record(ctx: Any, tool: str, target: str | None, **meta: Any) -> None:
        ledger.append((tool, target, meta))

    monkeypatch.setattr(mcp_server, "tool_ctx", tool_ctx)
    monkeypatch.setattr(mcp_server, "_ledger", record)
    monkeypatch.setattr(captured, "capture", capture)
    server = mcp_server.build_mcp(lambda: None)  # type: ignore[arg-type, return-value]
    result = await server.call_tool(
        "import_talent",
        {
            "profile": {
                "name": "Sara Rezaei",
                "emails": ["sara@candidate.test"],
                "experience": [{"title": "Engineer", "company": "DigiNow", "from": "2022"}],
            },
            "source": {"provider": "linkedin", "url": "https://www.linkedin.com/in/sara"},
            "pool_id": "pool_1",
        },
    )
    assert result.structured_content == {
        "talent_id": "tal_9",
        "created": True,
        "url": "https://app.ahanroba.test/talent/tal_9",
        "matched_on": None,
        "pool": {"pool_id": "pool_1", "added": True},
        "github": {"login": "sara", "stars": 3},
    }
    assert taken["scope"] == "ahanroba.talent:write"
    assert taken["fields"]["provider"] == "linkedin"
    assert taken["fields"]["emails"] == ["sara@candidate.test"]
    assert taken["fields"]["experience"] == [
        {"title": "Engineer", "company": "DigiNow", "from": "2022", "to": None}
    ]
    assert ledger == [("import_talent", "tal_9", {"provider": "linkedin", "created": True})]
    assert "sara@candidate.test" not in str(result.structured_content)
    for bad in (
        {"profile": {"name": "X"}, "source": {"provider": "linkedin", "url": "javascript:x"}},
        {"profile": {"name": "X"}, "source": {"provider": "Linked In", "url": "https://x.org"}},
        {"profile": {}, "source": {"provider": "linkedin", "url": "https://x.org/a"}},
    ):
        with pytest.raises(Exception, match=r"validation|Field required|pattern|String"):
            await server.call_tool("import_talent", bad)
