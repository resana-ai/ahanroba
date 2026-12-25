import asyncio
import inspect
import re
from pathlib import Path

import yaml
from fastapi.dependencies.models import Dependant
from fastapi.routing import APIRoute

from ahanroba_api.mcp.actions import PATH_PART, api_routes, parameters
from ahanroba_api.mcp.catalog import ACTIONS, CATALOG, STEPS
from ahanroba_api.mcp.coverage import NO_TOOL, OTHER_TOOLS, covered, document
from ahanroba_api.mcp.server import build_mcp

ROOT = Path(__file__).resolve().parents[4]
PRIVATE = {"contact_points", "address", "evidence_ref", "email", "phone", "value", "payload"}


def route_scope(route: APIRoute) -> str:
    def walk(found: Dependant) -> str:
        own = getattr(found.call, "scope", None)
        return own or next((s for d in found.dependencies if (s := walk(d))), "")

    return walk(route.dependant)


def _tools() -> dict[str, object]:
    server = build_mcp(lambda: None)  # type: ignore[arg-type, return-value]
    return {tool.name: tool for tool in asyncio.run(server.list_tools())}


def test_every_tool_is_catalogued_with_its_class_and_scope() -> None:
    tools = _tools()
    assert set(tools) == set(CATALOG)
    for name, (tool_class, scope) in CATALOG.items():
        annotations = tools[name].annotations  # type: ignore[attr-defined]
        assert annotations.read_only_hint is (tool_class == "read"), name
        assert annotations.open_world_hint is (tool_class == "outward"), name
        assert re.fullmatch(r"ahanroba\.[a-z_]+:(read|write)", scope), name
        assert len(tools[name].description) > 40, name  # type: ignore[attr-defined]
    assert {c for c, _ in CATALOG.values()} == {"read", "write", "outward"}
    assert [n for n, (c, _) in CATALOG.items() if c == "outward"] == ["start_campaign"]
    manifest = yaml.safe_load((ROOT / "deploy/resana/product.yaml").read_text(encoding="utf-8"))
    assert manifest["tools"] == {name: tool_class for name, (tool_class, _) in CATALOG.items()}


def test_reads_never_ask_for_a_write_scope() -> None:
    for name, (tool_class, scope) in CATALOG.items():
        if tool_class == "read":
            assert scope.endswith(":read"), name


def test_the_table_is_up_to_date() -> None:
    listed = {name: tool.description or "" for name, tool in _tools().items()}  # type: ignore[attr-defined]
    text = (ROOT / "docs" / "agent-actions.md").read_text(encoding="utf-8")
    assert text == document(listed)
    assert "docs/agent-actions.md" in (ROOT / "DEVELOPMENT.md").read_text(encoding="utf-8")


def test_every_action_of_the_pages_has_a_tool_or_a_reason() -> None:
    routes = set(api_routes())
    assert set(covered()) | set(NO_TOOL) == routes
    assert not set(covered()) & set(NO_TOOL)
    assert set(OTHER_TOOLS.values()) <= set(CATALOG)


def test_an_action_asks_for_the_right_of_its_route() -> None:
    for action in ACTIONS.values():
        route = route_scope(api_routes()[action.route])
        assert route, action.name
        assert action.scope in {route, route.replace(":read", ":write")}, action.name
        assert not PRIVATE & set(action.keep), action.name
        for name in PATH_PART.findall(action.page):
            assert name in {*parameters(action), "new_id"}, action.name


def test_a_version_can_be_read_and_every_step_has_a_record_to_look_up() -> None:
    routes = api_routes()
    for action in ACTIONS.values():
        if "if_match" in inspect.signature(routes[action.route].endpoint).parameters:
            look = action.version_in or action.route.split(" ", 1)[1]
            assert f"GET {look}" in routes, action.name
    plain = {PATH_PART.sub("{x}", route) for route in routes}
    for _, check in STEPS.values():
        assert not check or f"GET {PATH_PART.sub('{x}', check)}" in plain
