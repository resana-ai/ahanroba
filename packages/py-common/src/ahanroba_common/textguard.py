import json
import re
from typing import Any
from urllib.parse import unquote

from starlette.requests import Request
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from ahanroba_common.errors import problem_response

_UNSTORABLE = re.compile("[\x00\ud800-\udfff]")
_BODY_METHODS = {"POST", "PUT", "PATCH"}
MESSAGE = "text must not contain NUL or unpaired surrogate characters"


def unstorable_path(value: Any, path: tuple[str | int, ...] = ()) -> tuple[str | int, ...] | None:
    if isinstance(value, str):
        return path if _UNSTORABLE.search(value) else None
    if isinstance(value, dict):
        for key, item in value.items():
            if _UNSTORABLE.search(key):
                return (*path, key)
            found = unstorable_path(item, (*path, key))
            if found is not None:
                return found
    if isinstance(value, list):
        for index, item in enumerate(value):
            found = unstorable_path(item, (*path, index))
            if found is not None:
                return found
    return None


def _is_json(scope: Scope) -> bool:
    for name, value in scope.get("headers", []):
        if name == b"content-type":
            media: str = bytes(value).decode("latin-1").split(";", 1)[0].strip().casefold()
            return media == "application/json" or media.endswith("+json")
    return False


class TextGuard:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        location = self._url_problem(scope)
        if location is not None:
            await self._reject(scope, receive, send, location)
            return
        if scope["method"] not in _BODY_METHODS or not _is_json(scope):
            await self.app(scope, receive, send)
            return
        chunks: list[bytes] = []
        more = True
        while more:
            message = await receive()
            if message["type"] != "http.request":
                await self.app(scope, _replay([message], receive), send)
                return
            chunks.append(message.get("body", b""))
            more = message.get("more_body", False)
        body = b"".join(chunks)
        try:
            parsed = json.loads(body) if body else None
        except ValueError:
            parsed = None
        found = unstorable_path(parsed)
        if found is not None:
            await self._reject(scope, receive, send, ("body", *found))
            return
        await self.app(scope, _replay([{"type": "http.request", "body": body}], receive), send)

    @staticmethod
    def _url_problem(scope: Scope) -> tuple[str | int, ...] | None:
        if _UNSTORABLE.search(scope.get("path", "")):
            return ("path",)
        query = unquote(scope.get("query_string", b"").decode("latin-1"), errors="surrogateescape")
        if "\x00" in query:
            return ("query",)
        return None

    @staticmethod
    async def _reject(
        scope: Scope, receive: Receive, send: Send, loc: tuple[str | int, ...]
    ) -> None:
        response = problem_response(
            Request(scope),
            422,
            "validation-error",
            errors=[{"loc": list(loc), "msg": MESSAGE, "type": "string_unstorable"}],
        )
        await response(scope, receive, send)


def _replay(messages: list[Message], upstream: Receive) -> Receive:
    pending = list(messages)

    async def receive() -> Message:
        if pending:
            return pending.pop(0)
        return await upstream()

    return receive
