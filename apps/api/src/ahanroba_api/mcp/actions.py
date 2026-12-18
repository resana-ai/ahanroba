"""The tools that mirror one action of a page.

An action names a REST route. Its input schema is the route's own model and its handler calls that
route inside this process as the principal the MCP server verified, so rights, organisation, rules
and records are the route's. An answer holds only the fields the action names in ``keep``.
"""

import inspect
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from functools import cache
from typing import Annotated, Any, get_args, get_origin
from urllib.parse import quote
from uuid import uuid4

import httpx
from fastapi.params import Query
from fastapi.routing import APIRoute
from mcp.server.mcpserver import Context, MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import BaseModel, Field, TypeAdapter, ValidationError
from pydantic.fields import FieldInfo
from starlette.types import Receive, Scope, Send

from ahanroba_api.container import Services
from ahanroba_api.context import CARRIED
from ahanroba_api.db import mark_actor, set_tenant
from ahanroba_api.mcp.action_spec import Action as Action
from ahanroba_api.mcp.needed import decides, left_out
from ahanroba_api.mcp.rows import Rows, RowsFrom
from ahanroba_api.services.core import audit
from ahanroba_common.auth import Principal

IDENTIFIER = r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,79}$"
PATH_PART = re.compile(r"{(\w+)}")
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+")
MOBILE = re.compile(r"(?<!\d)(?:\+98|0098|0)9\d{9}(?!\d)")
# what every answer may hold, beside the fields an action names itself
COMMON = frozenset({"items", "next_cursor", "id", "status", "version", "ok", "error", "total"})
MOST_ROWS = 20
MOST_ASKED = 100
MOST_TEXT = 4000


@dataclass(frozen=True, slots=True)
class Call:
    method: str
    path: str
    query: dict[str, Any]
    body: Any
    tagged: bool


@cache
def api_routes() -> dict[str, APIRoute]:
    from ahanroba_api.api.v1 import admin, assist, discovery, live, outreach, talent

    return {
        f"{method} {route.path}": route
        for module in (admin, assist, discovery, live, outreach, talent)
        for route in module.router.routes
        if isinstance(route, APIRoute)
        for method in route.methods or ()
    }


def body_type(action: Action) -> type[BaseModel] | None:
    if action.body is not None:
        return action.body
    route = api_routes()[action.route]
    for spec in inspect.signature(route.endpoint, eval_str=True).parameters.values():
        if isinstance(spec.annotation, type) and issubclass(spec.annotation, BaseModel):
            return spec.annotation
    return None


def _optional(annotation: Any) -> Any:
    return annotation if type(None) in get_args(annotation) else annotation | None


def _field_type(info: FieldInfo, needed: bool) -> tuple[Any, Any]:
    kind = Annotated[(info.annotation, *info.metadata)] if info.metadata else info.annotation
    if needed:
        return kind, inspect.Parameter.empty
    default = info.get_default(call_default_factory=True)
    note = None if default in (None, [], {}) else f"default: {default}"
    return Annotated[_optional(kind), Field(description=note)], None


def _queries(route: APIRoute) -> dict[str, tuple[Any, Any]]:
    found = {}
    for spec in inspect.signature(route.endpoint, eval_str=True).parameters.values():
        kind, name = spec.annotation, spec.name
        if get_origin(kind) is Annotated:
            for part in get_args(kind)[1:]:
                if isinstance(part, Query) and part.alias:
                    name = part.alias
            kind = get_args(kind)[0]
        found[name] = (kind, spec.default)
    return found


def reached(action: Action, route: APIRoute, known: Mapping[str, Any]) -> dict[str, Any]:
    """How a read tool gets at the rows that did not fit into its first answer."""
    if action.kind != "read":
        return {}
    found: dict[str, Any] = {"rows_from": (RowsFrom | None, None)}
    if "cursor" in inspect.signature(route.endpoint).parameters and "cursor" not in known:
        found["cursor"] = (str | None, None)
    return found


def answered(res: httpx.Response, call: Call, first: int | None, show: Any) -> dict[str, Any]:
    """What the assistant sees of an answer, with a word about every list that was cut."""
    if not res.content:
        return {}
    raw = res.json()
    rows = Rows(first, MOST_ROWS, int(call.query.get("limit") or 0))
    data = show(raw, rows)
    out = data if isinstance(data, dict) else {"items": data}
    out |= rows.told()
    if isinstance(raw, dict) and raw.get("next_cursor"):
        out["next_cursor"] = raw["next_cursor"]
        out["more"] = "There are more rows: call again with cursor set to next_cursor."
    return out


def parameters(action: Action) -> dict[str, tuple[Any, Any]]:
    empty = inspect.Parameter.empty
    found: dict[str, tuple[Any, Any]] = {
        name: (Annotated[str, Field(pattern=IDENTIFIER)], empty)
        for name in PATH_PART.findall(action.route)
    }
    queries = _queries(api_routes()[action.route])
    for name in action.query:
        kind, default = queries[name]
        found[name] = (kind, empty) if default is empty else (_optional(kind), None)
    body = body_type(action)
    # a PUT replaces the whole part: a value left out would fall back to its default unnoticed
    method = action.route.split(" ", 1)[0]
    if body is not None:
        for name, info in body.model_fields.items():
            if name not in found and name not in action.fixed:
                found[name] = _field_type(info, decides(info, method, action.kind))
    found |= reached(action, api_routes()[action.route], found)
    return dict(sorted(found.items(), key=lambda item: item[1][1] is not empty))


def shown(value: Any, rows: Rows, keep: frozenset[str], name: str = "") -> Any:
    """Only the named fields, at any depth, with a phone number or address inside a text hidden."""
    if isinstance(value, dict):
        return {
            k: shown(v, rows, keep, f"{name}.{k}".strip(".")) for k, v in value.items() if k in keep
        }
    if isinstance(value, list):
        return [shown(v, rows, keep, name) for v in rows.cut(name or "items", value)]
    if isinstance(value, str):
        text = MOBILE.sub("[phone]", EMAIL.sub("[email]", value))
        return text if len(text) <= MOST_TEXT else text[:MOST_TEXT] + "…"
    return value


def fill(path: str, values: Mapping[str, Any]) -> str:
    def one(match: re.Match[str]) -> str:
        value = str(values.get(match[1]) or "")
        if not re.fullmatch(IDENTIFIER, value):
            raise ToolError(f"validation-error: {match[1]} is needed")
        return quote(value, safe="")

    return PATH_PART.sub(one, path)


def prepare(action: Action, values: dict[str, Any]) -> Call:
    route = api_routes()[action.route]
    method, path = action.route.split(" ", 1)
    plain = TypeAdapter(Any)
    query = {n: plain.dump_python(values[n], mode="json") for n in action.query if n in values}
    names = inspect.signature(route.endpoint).parameters
    if "limit" in names:
        query["limit"] = MOST_ROWS if "cursor" in names else MOST_ASKED
    if "cursor" in names and values.get("cursor"):
        query["cursor"] = values["cursor"]
    model, body = body_type(action), None
    if model is not None:
        given = {k: v for k, v in values.items() if k in model.model_fields}
        body = {
            **plain.dump_python(given, mode="json", exclude_unset=True, by_alias=True),
            **action.fixed,
        }
        if missing := left_out(model, body, method, action.kind, action.fixed):
            raise ToolError(f"validation-error: {missing}")
        try:
            model.model_validate(body)
        except ValidationError as exc:
            wrong = "; ".join(f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors())
            raise ToolError(f"validation-error: {wrong[:800]}") from exc
    return Call(method, fill(path, values), query, body, "if_match" in names)


async def request(
    app: Any, principal: Principal, call: Call, lang: str, tag: str | None = None
) -> httpx.Response:
    """The route itself, inside this process, as the principal this process already verified."""

    async def carried(scope: Scope, receive: Receive, send: Send) -> None:
        await app({**scope, CARRIED: principal}, receive, send)

    headers = {"X-Resana-Org": principal.org_id or "", "Accept-Language": lang}
    if call.method != "GET":
        headers["Idempotency-Key"] = uuid4().hex
    if tag:
        headers["If-Match"] = tag
    transport = httpx.ASGITransport(app=carried, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://ahanroba") as client:
        return await client.request(
            call.method,
            f"/v1{call.path}",
            params=call.query,
            json=call.body,
            headers=headers,
            timeout=60,
        )


def refused(res: httpx.Response) -> ToolError:
    try:
        data = res.json()
    except ValueError:
        data = {}
    if not isinstance(data, dict):
        data = {}
    slug = str(data.get("code") or data.get("type") or "error").rsplit("/", 1)[-1]
    text = str(data.get("detail") or data.get("title") or "Ahanroba could not do this")
    if errors := data.get("errors"):
        text = f"{text}: {str(errors)[:600]}"
    return ToolError(f"{slug}: {text.rstrip('.')}. Nothing was changed.")


async def current_tag(app: Any, principal: Principal, action: Action, call: Call) -> str | None:
    """The version the change is made on, so a later edit by someone else is not overwritten."""
    if not call.tagged:
        return None
    look = Call("GET", action.version_in or call.path, {}, None, False)
    res = await request(app, principal, look, "en")
    if not res.is_success:
        raise refused(res)
    if action.version_in:
        rows = {str(row["id"]): row["version"] for row in res.json()}
        record = call.path.rsplit("/", 1)[-1]
        if record not in rows:
            raise ToolError("not-found: No such record. Nothing was changed.")
        return f'"{rows[record]}"'
    tag: str | None = res.headers.get("etag")
    return tag


async def kept(services: Services, principal: Principal, tool: str, target: str | None) -> None:
    """The audit entry every tool writes."""
    async with services.sessionmaker() as session, session.begin():
        await set_tenant(session, principal.org_id)
        mark_actor(session, principal)
        audit(
            session,
            str(principal.org_id),
            principal.sub,
            f"mcp.{tool}",
            target,
            client_id=principal.client_id,
        )


def _page(services: Services, path: str) -> str:
    return f"{services.settings.public_url.rstrip('/')}{path}"


async def run_action(
    action: Action, services: Services, app: Any, c: Context, values: dict[str, Any]
) -> dict[str, Any]:
    from ahanroba_api.mcp.server import DEFAULT_LIMIT, tool_ctx

    given = {k: v for k, v in values.items() if v is not None}
    async with tool_ctx(services, c, action.scope, None, DEFAULT_LIMIT) as ctx:
        principal, lang = ctx.principal, ctx.lang
    call = prepare(action, given)
    tag = await current_tag(app, principal, action, call)
    res = await request(app, principal, call, lang, tag)
    if not res.is_success:
        raise refused(res)
    keep = COMMON | frozenset(action.keep)
    out = answered(res, call, given.get("rows_from"), lambda raw, rows: shown(raw, rows, keep))
    made = str(out.get("id") or "")
    target = next((given[name] for name in PATH_PART.findall(action.route)), made or None)
    await kept(services, principal, action.name, target)
    if action.kind != "read":
        out = {"status": "done", "action": action.name, "result": out}
        if action.undo:
            out["undo"] = action.undo
    known = {**given, "new_id": made}
    if action.page and all(known.get(name) for name in PATH_PART.findall(action.page)):
        out["page"] = _page(services, fill(action.page, known))
    return out


async def person_step(
    services: Services, app: Any, c: Context, step: str, record_id: str | None
) -> dict[str, Any]:
    """The page where a person does ``step``. Nothing is changed or prepared."""
    from ahanroba_api.mcp.catalog import STEPS
    from ahanroba_api.mcp.server import DEFAULT_LIMIT, tool_ctx

    if step not in STEPS:
        raise ToolError("validation-error: step is one of: " + ", ".join(STEPS))
    page, check = STEPS[step]
    async with tool_ctx(services, c, "ahanroba.talent:read", None, DEFAULT_LIMIT) as ctx:
        principal = ctx.principal
    path = fill(page, {"record_id": record_id})
    if check:
        look = Call("GET", fill(check, {"record_id": record_id}), {}, None, False)
        res = await request(app, principal, look, "en")
        if not res.is_success:
            raise refused(res)
    await kept(services, principal, "open_person_step", record_id)
    return {
        "status": "requires_human",
        "step": step,
        "page": _page(services, path),
        "note": "Nothing was changed. The person does this step on the page.",
    }


def register(
    server: MCPServer, services: Callable[[], Services], app: Callable[[], Any], action: Action
) -> None:
    async def handler(c: Context, **values: Any) -> dict[str, Any]:
        return await run_action(action, services(), app(), c, values)

    signature = inspect.Signature(
        [
            inspect.Parameter("c", inspect.Parameter.POSITIONAL_OR_KEYWORD, annotation=Context),
            *(
                inspect.Parameter(
                    name, inspect.Parameter.KEYWORD_ONLY, annotation=kind, default=default
                )
                for name, (kind, default) in parameters(action).items()
            ),
        ],
        return_annotation=dict[str, Any],
    )
    handler.__name__ = action.name
    handler.__annotations__ = {
        **{p.name: p.annotation for p in signature.parameters.values()},
        "return": dict[str, Any],
    }
    handler.__dict__["__signature__"] = signature
    server.add_tool(
        handler,
        name=action.name,
        description=action.description,
        annotations=ToolAnnotations(
            readOnlyHint=action.kind == "read",
            destructiveHint=False,
            idempotentHint=not action.route.startswith("POST "),
            openWorldHint=False,
        ),
    )
