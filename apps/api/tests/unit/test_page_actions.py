"""The tools that follow a page action: the caller's right, another organisation's record, and what
an answer holds. The routes are a stand-in here; their own rules are tested with the routes."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from types import SimpleNamespace
from typing import Annotated, Any, cast

import httpx
import pytest
from fastapi import Depends, FastAPI, Request
from fastapi.responses import JSONResponse
from mcp.server.mcpserver.exceptions import ToolError

from ahanroba_api.context import CARRIED, current_principal, get_services
from ahanroba_api.mcp import actions as page_actions
from ahanroba_api.mcp import server
from ahanroba_api.mcp.actions import person_step, run_action
from ahanroba_api.mcp.catalog import ACTIONS
from ahanroba_common.auth import Actor, Principal
from ahanroba_common.errors import Problem, install_problem_handlers

pytestmark = pytest.mark.anyio
OURS = {"tal_1", "pol_1", "cmp_1", "mis_1", "tpl_1"}


class Ahanroba:
    """The routes, for records of one organisation."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, str, Any, dict[str, str], Any]] = []
        self.kept: list[tuple[str, str | None]] = []
        self.app = FastAPI()
        self.app.add_api_route(
            "/{path:path}", self.answer, methods=["GET", "POST", "PUT", "PATCH", "DELETE"]
        )
        self.services = cast(
            Any, SimpleNamespace(settings=SimpleNamespace(public_url="https://a.example.test/"))
        )

    async def answer(self, path: str, request: Request) -> JSONResponse:
        body = await request.json() if await request.body() else None
        seen = request.scope.get(CARRIED)
        self.calls.append((request.method, path, body, dict(request.headers), seen))
        ids = [part for part in path.split("/") if "_" in part]
        if set(ids) - OURS:
            return JSONResponse({"code": "not-found", "title": "Not found"}, 404)
        if path == "v1/templates":
            return JSONResponse([{"id": "tpl_1", "version": 7}])
        row = {
            "id": ids[0] if ids else "cmp_1",
            "display_name": "Sina",
            "contact_points": [{"masked": "0912***0101"}],
            "body": "Call 09125550101 or sina@example.test",
        }
        return JSONResponse(row, headers={"ETag": '"3"'})

    def changes(self) -> list[tuple[str, str]]:
        return [(method, path) for method, path, *_ in self.calls if method != "GET"]


@pytest.fixture
def ahanroba(monkeypatch: pytest.MonkeyPatch) -> Ahanroba:
    found = Ahanroba()

    @asynccontextmanager
    async def ctx(_: Any, c: Any, scope: str, *__: Any) -> AsyncIterator[Any]:
        if scope not in c.scopes:
            raise ToolError("insufficient-scope")
        principal = Principal(
            sub="usr_1", scopes=frozenset(c.scopes), org_id="org_1", actor=Actor("resana-core")
        )
        yield SimpleNamespace(principal=principal, lang="fa")

    async def kept(_: Any, __: Any, tool: str, target: str | None) -> None:
        found.kept.append((tool, target))

    monkeypatch.setattr(server, "tool_ctx", ctx)
    monkeypatch.setattr(page_actions, "kept", kept)
    return found


async def call(ahanroba: Ahanroba, name: str, scope: str | None = None, /, **values: Any) -> Any:
    c = cast(Any, SimpleNamespace(scopes=[ACTIONS[name].scope if scope is None else scope]))
    return await run_action(ACTIONS[name], ahanroba.services, ahanroba.app, c, values)


async def test_the_right_is_checked_before_any_route(ahanroba: Ahanroba) -> None:
    with pytest.raises(ToolError, match="insufficient-scope"):
        await call(ahanroba, "update_pool", "ahanroba.pools:read", pool_id="pol_1", name="Shops")
    assert ahanroba.calls == []


async def test_a_record_of_another_organisation_is_refused(ahanroba: Ahanroba) -> None:
    for name, values in (
        ("get_pool", {"pool_id": "pol_9"}),
        ("update_pool", {"pool_id": "pol_9", "name": "Shops"}),
        ("update_message_template", {"template_id": "tpl_9", "name": "First note"}),
    ):
        with pytest.raises(ToolError, match="not-found"):
            await call(ahanroba, name, **values)
    assert ahanroba.changes() == []
    assert ahanroba.kept == []


async def test_a_change_runs_as_the_caller_on_the_version_that_was_read(ahanroba: Ahanroba) -> None:
    done = await call(ahanroba, "update_pool", pool_id="pol_1", name="Shops")
    assert done["status"] == "done"
    assert done["page"] == "https://a.example.test/pools/pol_1"
    method, path, body, headers, principal = ahanroba.calls[-1]
    assert (method, path, body) == ("PATCH", "v1/pools/pol_1", {"name": "Shops"})
    assert headers["if-match"] == '"3"'
    assert headers["idempotency-key"]
    assert principal.sub == "usr_1"
    assert principal.is_delegated, "an agent stays an agent on the route"
    assert ahanroba.kept == [("update_pool", "pol_1")]
    await call(ahanroba, "update_message_template", template_id="tpl_1", name="First note")
    assert ahanroba.calls[-1][3]["if-match"] == '"7"'


async def test_an_answer_never_holds_contact_details(ahanroba: Ahanroba) -> None:
    seen = await call(ahanroba, "get_campaign", campaign_id="cmp_1")
    assert "0912" not in str(seen)
    assert "example.test or" not in str(seen["body"])
    assert "sina@" not in str(seen)
    assert "contact_points" not in seen


async def test_a_step_for_a_person_only_gives_the_page(ahanroba: Ahanroba) -> None:
    c = cast(Any, SimpleNamespace(scopes=["ahanroba.talent:read"]))
    go = (ahanroba.services, ahanroba.app, c)
    found = await person_step(*go, "resume_or_cancel_campaign", "cmp_1")
    assert found["status"] == "requires_human"
    assert found["page"].endswith("/campaigns/cmp_1")
    with pytest.raises(ToolError, match="not-found"):
        await person_step(*go, "resume_or_cancel_campaign", "cmp_9")
    with pytest.raises(ToolError, match="step is one of"):
        await person_step(*go, "send_everything", None)
    assert ahanroba.changes() == []


async def test_the_principal_is_taken_from_inside_the_process_only() -> None:
    """A request from outside cannot name its principal: only the ASGI scope carries it."""
    app = FastAPI()
    install_problem_handlers(app)

    async def refuse(_: str) -> dict[str, Any]:
        raise Problem(401, "unauthenticated")

    verifier = SimpleNamespace(verify=refuse)
    app.dependency_overrides[get_services] = lambda: SimpleNamespace(user_verifier=verifier)

    @app.get("/who")
    async def who(principal: Annotated[Principal, Depends(current_principal)]) -> str:
        return principal.sub

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://t") as client:
        for headers in ({}, {CARRIED: "usr_1"}, {"Authorization": "Bearer x", CARRIED: "usr_1"}):
            assert (await client.get("/who", headers=headers)).status_code == 401
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=carrying(app)), base_url="http://t"
    ) as client:
        assert (await client.get("/who")).json() == "usr_1"


def carrying(app: FastAPI) -> Any:
    async def wrapped(scope: Any, receive: Any, send: Any) -> None:
        principal = Principal(sub="usr_1", scopes=frozenset())
        await app({**scope, CARRIED: principal}, receive, send)

    return wrapped
