import asyncio
import base64
from importlib.metadata import version

import pytest
from aiohttp import web
from aiohttp.test_utils import TestServer
from pydantic import ValidationError

from ahanroba_search.container import build_index
from ahanroba_search.settings import Settings


@pytest.mark.anyio
# These listeners run on loopback with synthetic credentials. Keep warnings enabled in production.
@pytest.mark.filterwarnings("ignore:Api key is used with an insecure connection:UserWarning")
@pytest.mark.filterwarnings("ignore:enable_cleanup_closed ignored:DeprecationWarning:aiohttp")
@pytest.mark.parametrize("authenticated", [True, False])
async def test_index_credentials_stay_with_their_endpoint(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture, authenticated: bool
) -> None:
    seen: dict[str, tuple[str | None, str | None]] = {}
    checked = asyncio.Event()

    async def probe(request: web.Request) -> web.Response:
        key = f"{request.method} {request.path}"
        seen[key] = request.headers.get("Authorization"), request.headers.get("api-key")
        if request.path == "/collections":
            return web.json_response({"result": {"collections": []}, "status": "ok", "time": 0})
        if key == "GET /":
            checked.set()
        return web.json_response({"version": version("qdrant-client")})

    lexical = web.Application()
    lexical.router.add_head("/", probe)
    vectors = web.Application()
    vectors.router.add_get("/", probe)
    vectors.router.add_get("/collections", probe)
    async with TestServer(lexical) as opensearch, TestServer(vectors) as qdrant:
        values = {
            "OPENSEARCH_USERNAME": "synthetic-user",
            "OPENSEARCH_PASSWORD": "synthetic:password",
            "QDRANT_API_KEY": "synthetic-key",
        }
        for field, value in values.items():
            monkeypatch.setenv("AHANROBA_SEARCH_" + field, value if authenticated else "")
        monkeypatch.setenv("AHANROBA_SEARCH_CLIENT_SECRET", "synthetic-client")
        monkeypatch.setenv("AHANROBA_SEARCH_OPENSEARCH_URL", str(opensearch.make_url("/")))
        monkeypatch.setenv("AHANROBA_SEARCH_QDRANT_URL", str(qdrant.make_url("/")))
        settings = Settings()
        index = build_index(settings)
        try:
            await index.ping()
            # The Qdrant client checks its server version in a separate thread.
            await asyncio.wait_for(checked.wait(), timeout=5)
        finally:
            await index.close()
    basic = "Basic " + base64.b64encode(b"synthetic-user:synthetic:password").decode()
    assert seen["HEAD /"] == (basic if authenticated else None, None)
    assert seen["GET /collections"] == (None, "synthetic-key" if authenticated else None)
    for secret in (*values.values(), basic):
        assert secret not in repr(settings)
        assert secret not in caplog.text


@pytest.mark.parametrize(
    "variable",
    ["OPENSEARCH_USERNAME", "OPENSEARCH_PASSWORD", "OPENSEARCH_URL", "QDRANT_URL"],
)
def test_reject_partial_or_embedded_credentials(
    monkeypatch: pytest.MonkeyPatch, variable: str
) -> None:
    monkeypatch.setenv("AHANROBA_SEARCH_CLIENT_SECRET", "synthetic-client")
    monkeypatch.setenv("AHANROBA_SEARCH_OPENSEARCH_PASSWORD", "")
    monkeypatch.setenv("AHANROBA_SEARCH_OPENSEARCH_USERNAME", "")
    monkeypatch.setenv(
        "AHANROBA_SEARCH_" + variable, "https://account:synthetic-secret@example.test"
    )
    with pytest.raises(ValidationError) as exc:
        Settings()
    assert "synthetic-secret" not in str(exc.value)
