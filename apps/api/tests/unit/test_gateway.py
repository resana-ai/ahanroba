import asyncio
import json
import time
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import httpx
import jwt
import pytest
import yaml
from cryptography.hazmat.primitives.asymmetric import rsa

from ahanroba_api.mcp.catalog import CATALOG
from ahanroba_api.services import gateway
from ahanroba_api.settings import Settings
from ahanroba_common.auth import Actor, JwtVerifier, Principal
from ahanroba_common.errors import Problem

pytestmark = pytest.mark.anyio

CORE = "http://core.localhost:8080"
COMPANY = "org_company_1"
WORKSPACE = "org_workspace_1"
KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
OTHER_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)


def settings(**extra: object) -> Settings:
    return Settings.model_validate(
        {
            "platform_client_secret": "x",
            "sending_domain": "mail.ahanroba.test",
            "contact_master_key": "a" * 44,
            "contact_hash_key": "b" * 48,
            "s3_access_key": "s3",
            "s3_secret_key": "s3-secret",
            "public_url": "http://ahanroba.localhost:3000",
            "ecosystem_token_url": f"{CORE}/oauth/token",
            "ecosystem_client_secret": "ahanroba-api-dev-secret",
            "ecosystem_mcp_url": "http://ahanroba-api.localhost:8200/",
            **extra,
        }
    )


def jwks() -> dict[str, Any]:
    jwk = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(KEY.public_key()))
    jwk.update({"kid": "core-1", "use": "sig", "alg": "RS256"})
    return {"keys": [jwk]}


def agent_token(key: Any = KEY, **claims: Any) -> str:
    now = int(time.time())
    body = {
        "iss": CORE,
        "sub": "usr_core_negar",
        "aud": ["ahanroba", "resana"],
        "azp": "resana-agent",
        "client_id": "resana-agent",
        "resana_actor": "agent",
        "scope": "ahanroba.search:read ahanroba.pools:write",
        "orgs": [COMPANY],
        "email": "Negar@DigiNow.example",
        "email_verified": True,
        "iat": now,
        "exp": now + 300,
        **claims,
    }
    return jwt.encode(body, key, algorithm="RS256", headers={"kid": "core-1"})


class Members:
    def __init__(self, members: dict[str, list[dict[str, Any]]]) -> None:
        self.members = members
        self.asked: list[str] = []

    async def org_members(self, org_id: str) -> list[dict[str, Any]]:
        self.asked.append(org_id)
        return self.members.get(org_id, [])


def services(members: dict[str, list[dict[str, Any]]] | None = None) -> SimpleNamespace:
    return SimpleNamespace(
        settings=settings(),
        gateway_verifier=JwtVerifier(
            f"{CORE}/.well-known/jwks.json", CORE, "ahanroba", jwks=jwks()
        ),
        platform=Members(
            members
            if members is not None
            else {
                WORKSPACE: [
                    {"user_id": "usr_ahanroba_1", "email": "someone@diginow.example"},
                    {"user_id": "usr_ahanroba_negar", "email": "negar@diginow.example"},
                ]
            }
        ),
    )


@pytest.fixture
def linked(monkeypatch: pytest.MonkeyPatch) -> dict[str, list[str]]:
    links = {COMPANY: [WORKSPACE]}

    async def linked_workspaces(_: Any, company: str) -> list[str]:
        return links.get(company, [])

    monkeypatch.setattr(gateway, "linked_workspaces", linked_workspaces)
    return links


def test_the_tools_are_offered_only_with_the_whole_link_set_up() -> None:
    assert gateway.offered(settings())
    assert not gateway.offered(settings(ecosystem_mcp_url=None))
    assert not gateway.offered(settings(ecosystem_client_secret=""))
    assert not gateway.offered(settings(ecosystem_token_url=None))
    assert gateway.verifier(settings(ecosystem_mcp_url=None)) is None
    assert settings().shared_core_url == CORE
    assert settings().shared_core_issuer == CORE
    split = settings(
        ecosystem_token_url="http://platform.core.svc:8080/oauth/token",
        ecosystem_issuer="https://core.resana.ai/",
    )
    assert split.shared_core_url == "http://platform.core.svc:8080"
    assert split.shared_core_issuer == "https://core.resana.ai"


def test_the_manifest_lists_every_tool_with_its_class_and_scope() -> None:
    manifest = gateway.manifest(settings())
    names = [scope["name"] for scope in manifest["scopes"]]
    assert names == sorted({scope for _, scope in CATALOG.values()})
    assert all(name.startswith("ahanroba.") for name in names)
    assert manifest["agent_scopes"] == names
    assert manifest["actions"] == {name: cls for name, (cls, _) in CATALOG.items()}
    assert manifest["gateway"] == {"base_url": "http://ahanroba-api.localhost:8200"}
    assert manifest["app_url"] == "http://ahanroba.localhost:3000"
    pools = next(s for s in manifest["scopes"] if s["name"] == "ahanroba.pools:write")
    assert pools["description_en"] == "Ahanroba: talent pools, change"
    assert pools["description_fa"] == "آهن‌ربا: تغییر مخزن‌های استعداد"


def test_core_v2_manifest_tracks_tools_and_leaves_staff_scopes_out_of_delegation() -> None:
    root = Path(__file__).resolve().parents[4]
    document = yaml.safe_load((root / "deploy/resana/product.yaml").read_text())
    assert document["tools"] == {name: cls for name, (cls, _) in CATALOG.items()}
    agent_scopes = {s["name"] for s in document["scopes"] if isinstance(s, dict) and s.get("agent")}
    assert agent_scopes == {scope for _, scope in CATALOG.values()}
    assert "ahanroba.ops:write" not in agent_scopes
    api = next(c for c in document["oidc_clients"] if c["client_id"] == "ahanroba-api")
    assert {"core.people:read", "kadr.transfers:write"} <= set(api["scopes"])
    assert not settings().ecosystem_legacy_registration


async def test_registration_uses_the_products_own_client_and_puts_the_manifest() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        if request.url.path == "/oauth/token":
            return httpx.Response(200, json={"access_token": "svc-token", "token_type": "Bearer"})
        return httpx.Response(200, json={"id": "ahanroba"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        await gateway.register(settings(), http)
    token, put = seen
    assert dict(x.split("=") for x in token.content.decode().split("&")) == {
        "grant_type": "client_credentials",
        "scope": "platform",
    }
    assert token.headers["authorization"].startswith("Basic ")
    assert put.method == "PUT"
    assert str(put.url) == f"{CORE}/platform/v1/products/ahanroba"
    assert put.headers["authorization"] == "Bearer svc-token"
    assert json.loads(put.content) == gateway.manifest(settings())


async def test_registration_keeps_trying_until_it_is_stopped(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    stop = asyncio.Event()
    tries: list[int] = []

    async def failing(_: Settings, __: httpx.AsyncClient) -> None:
        tries.append(1)
        stop.set()
        raise httpx.ConnectError("core is starting")

    monkeypatch.setattr(gateway, "register", failing)
    await asyncio.wait_for(gateway.keep_registered(settings(), stop), timeout=2)
    assert tries == [1]

    done: list[int] = []

    async def working(_: Settings, __: httpx.AsyncClient) -> None:
        done.append(1)

    monkeypatch.setattr(gateway, "register", working)
    await asyncio.wait_for(gateway.keep_registered(settings(), asyncio.Event()), timeout=2)
    assert done == [1]


async def test_inside_a_cluster_keys_and_registration_use_the_internal_address() -> None:
    split = settings(
        ecosystem_token_url="http://platform.core.svc:8080/oauth/token",
        ecosystem_issuer="https://core.resana.ai",
    )
    check = gateway.verifier(split)
    assert check is not None
    assert check._jwks_url == "http://platform.core.svc:8080/.well-known/jwks.json"
    assert check._issuer == "https://core.resana.ai"
    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(str(request.url))
        return httpx.Response(200, json={"access_token": "t"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        await gateway.register(split, http)
    assert seen == [
        "http://platform.core.svc:8080/oauth/token",
        "http://platform.core.svc:8080/platform/v1/products/ahanroba",
    ]
    assert gateway.from_shared_core(split, agent_token(iss="https://core.resana.ai"))
    assert not gateway.from_shared_core(split, agent_token(iss="http://platform.core.svc:8080"))


def test_only_tokens_from_the_shared_core_take_the_gateway_path() -> None:
    assert gateway.from_shared_core(settings(), agent_token())
    assert gateway.from_shared_core(settings(), agent_token(iss=f"{CORE}/"))
    assert not gateway.from_shared_core(settings(), agent_token(iss="http://localhost:8090"))
    assert not gateway.from_shared_core(settings(), "not-a-token")
    assert not gateway.from_shared_core(settings(ecosystem_mcp_url=None), agent_token())


async def test_an_agent_token_acts_as_the_linked_workspace_member_with_that_email(
    linked: dict[str, list[str]],
) -> None:
    svc = services()
    principal = await gateway.federated_principal(svc, agent_token(), COMPANY)
    assert principal == Principal(
        sub="usr_ahanroba_negar",
        scopes=frozenset({"ahanroba.search:read", "ahanroba.pools:write"}),
        org_id=WORKSPACE,
        client_id="resana-agent",
        actor=Actor("resana-agent"),
    )
    assert principal.token is None
    assert svc.platform.asked == [WORKSPACE]


async def test_exchanged_token_needs_no_org_header_and_preserves_the_actor(
    linked: dict[str, list[str]], monkeypatch: pytest.MonkeyPatch
) -> None:
    async def member(_: Settings, subject: str, company: str) -> dict[str, Any]:
        assert (subject, company) == ("usr_core_negar", COMPANY)
        return {"email": "negar@diginow.example", "email_verified": True}

    monkeypatch.setattr(gateway, "_core_member", member)
    token = agent_token(
        org_id=COMPANY,
        orgs=None,
        email=None,
        email_verified=None,
        token_type="exchanged",
        act={"sub": "resana-core", "run": "run_1"},
    )
    principal = await gateway.federated_principal(services(), token, None)
    assert principal.org_id == WORKSPACE
    assert principal.sub == "usr_ahanroba_negar"
    assert principal.actor == Actor("resana-core", "run_1")
    with pytest.raises(Problem) as refused:
        await gateway.federated_principal(services(), token, "org_other")
    assert refused.value.status == 403


@pytest.mark.parametrize("orgs", [[], [{"id": "other"}], None, COMPANY])
async def test_core_v2_membership_must_be_current_and_specific_to_the_company(
    orgs: object, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def token(_: Any) -> str:
        return "service-token"

    async def person(_: Any, url: str, headers: dict[str, str]) -> httpx.Response:
        assert url == f"{CORE}/platform/v1/users/usr_1"
        assert headers["Authorization"] == "Bearer service-token"
        return httpx.Response(
            200, request=httpx.Request("GET", url), json={"id": "usr_1", "orgs": orgs}
        )

    monkeypatch.setattr(gateway.ServiceTokenProvider, "token", token)
    monkeypatch.setattr(httpx.AsyncClient, "get", person)
    with pytest.raises(Problem) as refused:
        await gateway._core_member(settings(), "usr_1", COMPANY)
    assert refused.value.status == 403


@pytest.mark.parametrize(
    ("company", "claims", "detail"),
    [
        (None, {}, "not for this company"),
        ("org_company_2", {}, "not for this company"),
        (COMPANY, {"email": ""}, "no verified e-mail"),
        (COMPANY, {"email_verified": False}, "no verified e-mail"),
        (COMPANY, {"email_verified": "true"}, "no verified e-mail"),
        (COMPANY, {"email": "stranger@diginow.example"}, "not a member"),
    ],
)
async def test_an_agent_token_is_refused_outside_its_company_or_membership(
    linked: dict[str, list[str]], company: str | None, claims: dict[str, Any], detail: str
) -> None:
    with pytest.raises(Problem) as refused:
        await gateway.federated_principal(services(), agent_token(**claims), company)
    assert refused.value.status == 403
    assert detail in str(refused.value.detail)


async def test_a_company_with_no_or_several_linked_workspaces_is_refused(
    linked: dict[str, list[str]],
) -> None:
    linked[COMPANY] = []
    with pytest.raises(Problem) as none:
        await gateway.federated_principal(services(), agent_token(), COMPANY)
    assert "No Ahanroba workspace" in str(none.value.detail)

    member = {"user_id": "usr_x", "email": "negar@diginow.example"}
    linked[COMPANY] = [WORKSPACE, "org_workspace_2"]
    svc = services({WORKSPACE: [member], "org_workspace_2": [member]})
    with pytest.raises(Problem) as several:
        await gateway.federated_principal(svc, agent_token(), COMPANY)
    assert "Several" in str(several.value.detail)


@pytest.mark.parametrize(
    ("key", "claims"),
    [
        (OTHER_KEY, {}),
        (KEY, {"aud": ["kadr", "resana"]}),
        (KEY, {"iss": "http://elsewhere"}),
        (KEY, {"exp": int(time.time()) - 5}),
    ],
)
async def test_a_token_that_does_not_verify_is_unauthenticated(
    linked: dict[str, list[str]], key: Any, claims: dict[str, Any]
) -> None:
    with pytest.raises(Problem) as refused:
        await gateway.federated_principal(services(), agent_token(key, **claims), COMPANY)
    assert refused.value.status == 401


async def test_without_the_link_set_up_no_agent_token_is_accepted(
    linked: dict[str, list[str]],
) -> None:
    svc = services()
    svc.gateway_verifier = None
    with pytest.raises(Problem) as refused:
        await gateway.federated_principal(svc, agent_token(), COMPANY)
    assert refused.value.status == 401
