from collections.abc import Iterator

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import BaseModel

from ahanroba_common import ratelimit
from ahanroba_common.errors import install_problem_handlers
from ahanroba_common.textguard import TextGuard, unstorable_path


class Note(BaseModel):
    body: str
    tags: list[str] = []


def _client() -> TestClient:
    app = FastAPI()
    install_problem_handlers(app)
    app.add_middleware(TextGuard)

    @app.post("/notes")
    async def create(note: Note) -> Note:
        return note

    @app.get("/notes/{note_id}")
    async def read(note_id: str, q: str = "") -> dict[str, str]:
        return {"id": note_id, "q": q}

    return TestClient(app)


def test_clean_json_reaches_the_endpoint_unchanged() -> None:
    resp = _client().post("/notes", json={"body": "سلام", "tags": ["go", "🚀"]})
    assert resp.status_code == 200
    assert resp.json() == {"body": "سلام", "tags": ["go", "🚀"]}


@pytest.mark.parametrize(
    ("raw", "loc"),
    [
        (b'{"body": "a\\u0000b"}', ["body", "body"]),
        (b'{"body": "ok", "tags": ["x", "\\ud800"]}', ["body", "tags", 1]),
        (b'{"body": "ok", "\\u0000": 1}', ["body", "\x00"]),
    ],
)
def test_text_postgres_cannot_store_is_rejected(raw: bytes, loc: list[object]) -> None:
    resp = _client().post("/notes", content=raw, headers={"Content-Type": "application/json"})
    assert resp.status_code == 422
    body = resp.json()
    assert body["code"] == "validation_error"
    assert body["errors"][0]["loc"] == loc
    assert body["errors"][0]["type"] == "string_unstorable"


def test_escaped_backslash_before_u0000_is_plain_text() -> None:
    resp = _client().post(
        "/notes", content=b'{"body": "\\\\u0000"}', headers={"Content-Type": "application/json"}
    )
    assert resp.status_code == 200
    assert resp.json()["body"] == "\\u0000"


def test_nul_in_path_or_query_is_rejected() -> None:
    client = _client()
    assert client.get("/notes/a%00b").json()["errors"][0]["loc"] == ["path"]
    assert client.get("/notes/a?q=x%00y").json()["errors"][0]["loc"] == ["query"]
    assert client.get("/notes/a?q=ok").status_code == 200


def test_malformed_json_is_left_to_the_framework() -> None:
    resp = _client().post("/notes", content=b"{nope", headers={"Content-Type": "application/json"})
    assert resp.status_code == 422
    assert resp.json()["errors"][0]["type"] == "json_invalid"


def test_unstorable_path_walks_nested_values() -> None:
    assert unstorable_path({"a": [{"b": "ok"}, {"c": "x\x00"}]}) == ("a", 1, "c")
    assert unstorable_path({"a": 1, "b": None, "c": [True]}) is None


@pytest.fixture
def overrides() -> Iterator[None]:
    yield
    ratelimit.configure({})


@pytest.mark.usefixtures("overrides")
def test_rate_limit_overrides_replace_named_rules_only() -> None:
    writes = ratelimit.Limit("writes", 60, 60)
    reads = ratelimit.Limit("reads", 120, 60)
    ratelimit.configure({"writes": (1000, 30)})
    assert ratelimit.effective(writes) == ratelimit.Limit("writes", 1000, 30)
    assert ratelimit.effective(reads) is reads
    ratelimit.configure({})
    assert ratelimit.effective(writes) is writes
