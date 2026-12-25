from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from ahanroba_api.main import create_app
from ahanroba_api.mcp.catalog import CATALOG
from ahanroba_api.services.gateway import offered
from ahanroba_api.settings import Settings

HEADERS = {
    "Accept": "application/json, text/event-stream",
    "MCP-Protocol-Version": "2025-06-18",
}


@pytest.fixture
def client(request: pytest.FixtureRequest) -> TestClient:
    server_root, app_root = getattr(request, "param", ("", ""))
    settings = Settings.model_validate(
        {
            "platform_client_secret": "x",
            "sending_domain": "mail.ahanroba.test",
            "contact_master_key": "a" * 44,
            "contact_hash_key": "b" * 48,
            "s3_access_key": "s3",
            "s3_secret_key": "s3-secret",
            "root_path": app_root,
        }
    )
    app = create_app(settings, SimpleNamespace(storage=None))  # type: ignore[arg-type]
    return TestClient(app, root_path=server_root)


@pytest.mark.parametrize(
    ("client", "prefix"),
    [(("", ""), ""), (("/api", ""), "/api"), (("", "/api"), ""), (("/api", "/api"), "/api")],
    indirect=["client"],
)
@pytest.mark.parametrize("path", ["/mcp", "/mcp/"])
def test_the_tools_answer_on_the_path_with_and_without_a_slash(
    client: TestClient, prefix: str, path: str
) -> None:
    with client:
        resp = client.post(
            f"{prefix}{path}",
            json={"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
            headers=HEADERS,
            follow_redirects=False,
        )
    assert resp.status_code == 200, resp.text[:200]
    assert {tool["name"] for tool in resp.json()["result"]["tools"]} == set(CATALOG)


def test_production_requires_complete_shared_settings_but_allows_standalone() -> None:
    local = {
        "env": "prod",
        "platform_client_secret": "synthetic-core-client-value",
        "database_url": "postgresql+asyncpg://ahanroba:a-long-synthetic-word@db:5432/ahanroba",
        "sending_domain": "mail.ahanroba.test",
        "contact_master_key": "a" * 44,
        "contact_hash_key": "b" * 48,
        "s3_access_key": "s3",
        "s3_secret_key": "s3-secret",
        "mcp_allowed_hosts": ["ahanroba-api:8000"],
        "ecosystem_token_url": "",
        "ecosystem_mcp_url": "",
        "ecosystem_client_secret": "",
        "kadr_api_url": "",
    }
    assert not offered(Settings.model_validate(local))
    for name, value in (
        ("webhooks_allow_private_targets", True),
        ("mcp_allowed_hosts", []),
        ("platform_client_secret", " "),
        ("platform_client_secret", "ahanroba-api-dev-secret"),
        ("contact_master_key", "short"),
        ("contact_hash_key", "change-me" * 5),
        ("database_url", "postgresql+asyncpg://ahanroba:ahanroba@db:5432/ahanroba"),
    ):
        with pytest.raises(ValidationError, match=name):
            Settings.model_validate({**local, name: value})
    linked = {**local, "ecosystem_mcp_url": "http://ahanroba-api:8000"}
    with pytest.raises(ValidationError, match="ecosystem_token_url"):
        Settings.model_validate(linked)
    linked["ecosystem_token_url"] = "http://core:8000/oauth/token"
    with pytest.raises(ValidationError, match="ecosystem_client_secret"):
        Settings.model_validate(linked)
    linked["ecosystem_client_secret"] = "synthetic"
    assert offered(Settings.model_validate(linked))
