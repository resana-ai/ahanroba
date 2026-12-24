import asyncio
import json
import ssl
import time
from dataclasses import dataclass
from typing import Any, Protocol

import httpx
from anthropic.types import MessageParam, ToolChoiceToolParam, ToolParam

QUOTA_WINDOW_S = 60.0


class ProviderUnavailable(Exception):
    pass


class ProviderRejected(Exception):
    pass


@dataclass(frozen=True, slots=True)
class Completion:
    content: dict[str, Any] | None
    raw: str
    model: str
    input_tokens: int
    output_tokens: int


class ChatProvider(Protocol):
    name: str

    async def complete(
        self,
        *,
        model: str,
        system: str,
        messages: list[dict[str, str]],
        schema: dict[str, Any],
        max_tokens: int,
        temperature: float,
    ) -> Completion: ...

    async def aclose(self) -> None: ...


def loads_object(text: str) -> dict[str, Any] | None:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.strip("`")
        cleaned = cleaned.split("\n", 1)[1] if "\n" in cleaned else cleaned
    start, end = cleaned.find("{"), cleaned.rfind("}")
    if start < 0 or end <= start:
        return None
    try:
        value = json.loads(cleaned[start : end + 1])
    except ValueError:
        return None
    return value if isinstance(value, dict) else None


class AnthropicProvider:
    name = "anthropic"

    def __init__(self, api_key: str, timeout: float) -> None:
        from anthropic import AsyncAnthropic

        self._client = AsyncAnthropic(api_key=api_key, timeout=timeout, max_retries=2)

    async def complete(
        self,
        *,
        model: str,
        system: str,
        messages: list[dict[str, str]],
        schema: dict[str, Any],
        max_tokens: int,
        temperature: float,
    ) -> Completion:
        import anthropic

        tool: ToolParam = {
            "name": "respond",
            "description": "Return the final answer as structured data that matches the schema exactly.",
            "input_schema": schema,
        }
        choice: ToolChoiceToolParam = {"type": "tool", "name": "respond"}
        history: list[MessageParam] = [
            {"role": "assistant" if m["role"] == "assistant" else "user", "content": m["content"]}
            for m in messages
        ]
        try:
            response = await self._client.messages.create(
                model=model,
                system=system,
                max_tokens=max_tokens,
                messages=history,
                tools=[tool],
                tool_choice=choice,
            )
        except (
            anthropic.APIConnectionError,
            anthropic.RateLimitError,
            anthropic.InternalServerError,
        ) as exc:
            raise ProviderUnavailable(str(exc)) from exc
        except anthropic.APIStatusError as exc:
            if exc.status_code >= 500 or exc.status_code == 529:
                raise ProviderUnavailable(str(exc)) from exc
            raise ProviderRejected(str(exc)) from exc
        content: dict[str, Any] | None = None
        raw = ""
        for block in response.content:
            if block.type == "tool_use" and isinstance(block.input, dict):
                content = dict(block.input)
                raw = json.dumps(content, ensure_ascii=False)
            elif block.type == "text":
                raw = raw or block.text
        return Completion(
            content=content if content is not None else loads_object(raw),
            raw=raw,
            model=response.model,
            input_tokens=response.usage.input_tokens,
            output_tokens=response.usage.output_tokens,
        )

    async def aclose(self) -> None:
        await self._client.close()


def _untrusted(exc: BaseException) -> bool:
    seen: BaseException | None = exc
    while seen is not None:
        if isinstance(seen, ssl.SSLCertVerificationError):
            return True
        seen = seen.__cause__ or seen.__context__
    return False


class OpenAICompatibleProvider:
    name = "openai"

    def __init__(
        self,
        base_url: str,
        api_key: str | None,
        timeout: float,
        *,
        fallback_models: list[str] | None = None,
        max_retries: int = 3,
        app_name: str | None = None,
        app_url: str | None = None,
        extra_body: dict[str, Any] | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
        outage_s: float = 30.0,
    ) -> None:
        headers: dict[str, str] = {}
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"
        if app_url:
            headers["HTTP-Referer"] = app_url
        if app_name:
            headers["X-Title"] = app_name
        self._client = httpx.AsyncClient(
            base_url=base_url.rstrip("/"), headers=headers, timeout=timeout, transport=transport
        )
        self._fallbacks = [m for m in (fallback_models or []) if m]
        self._retries = max(1, max_retries)
        self._json_object_only: set[str] = set()
        self._extra = dict(extra_body or {})
        self._exhausted_until = 0.0
        self._down_until = 0.0
        self._outage_s = outage_s

    @staticmethod
    def _quota_reset(resp: httpx.Response) -> float | None:
        headers = {k.lower(): v for k, v in resp.headers.items()}
        try:
            body = resp.json()
        except ValueError:
            body = None
        error = body.get("error") if isinstance(body, dict) else None
        metadata = error.get("metadata") if isinstance(error, dict) else None
        relayed = metadata.get("headers") if isinstance(metadata, dict) else None
        if isinstance(relayed, dict):
            headers |= {str(k).lower(): str(v) for k, v in relayed.items()}
        reset = headers.get("x-ratelimit-reset", "")
        if headers.get("x-ratelimit-remaining") != "0" or not reset.isdigit():
            return None
        at = int(reset) / 1000
        return at if at - time.time() > QUOTA_WINDOW_S else None

    def _payload(
        self,
        model: str,
        system: str,
        messages: list[dict[str, str]],
        schema: dict[str, Any],
        max_tokens: int,
        temperature: float,
    ) -> dict[str, Any]:
        structured = model not in self._json_object_only
        prompt_system = (
            system
            if structured
            else f"{system}\n\nReply with one JSON object that matches this JSON Schema:\n{json.dumps(schema, ensure_ascii=False)}"
        )
        payload: dict[str, Any] = {
            "model": model,
            "messages": [{"role": "system", "content": prompt_system}, *messages],
            "max_tokens": max_tokens,
            "temperature": temperature,
            "response_format": (
                {
                    "type": "json_schema",
                    "json_schema": {"name": "respond", "schema": schema, "strict": False},
                }
                if structured
                else {"type": "json_object"}
            ),
        }
        fallbacks = [m for m in self._fallbacks if m != model]
        if fallbacks:
            payload["models"] = [model, *fallbacks]
        return {**payload, **self._extra}

    async def complete(
        self,
        *,
        model: str,
        system: str,
        messages: list[dict[str, str]],
        schema: dict[str, Any],
        max_tokens: int,
        temperature: float,
    ) -> Completion:
        if self._exhausted_until > time.time():
            raise ProviderUnavailable(f"quota exhausted until {self._exhausted_until:.0f}")
        if self._down_until > time.time():
            raise ProviderUnavailable(f"provider unreachable until {self._down_until:.0f}")
        delay = 2.0
        last = "no attempt"
        unreachable = 0
        for attempt in range(self._retries):
            payload = self._payload(model, system, messages, schema, max_tokens, temperature)
            try:
                resp = await self._client.post("/chat/completions", json=payload)
            except httpx.HTTPError as exc:
                last = str(exc)
                unreachable += 1
                if _untrusted(exc):
                    break
                if attempt < self._retries - 1:
                    await asyncio.sleep(delay)
                delay *= 2
                continue
            if (
                resp.status_code == 400
                and "json_schema" in resp.text
                and model not in self._json_object_only
            ):
                self._json_object_only.add(model)
                continue
            if resp.status_code == 429 and (reset := self._quota_reset(resp)) is not None:
                self._exhausted_until = reset
                raise ProviderUnavailable(f"quota exhausted until {reset:.0f}")
            if resp.status_code == 429 or resp.status_code >= 500:
                last = f"{resp.status_code}: {resp.text[:200]}"
                retry_after = resp.headers.get("retry-after")
                wait = float(retry_after) if retry_after and retry_after.isdigit() else delay
                if attempt < self._retries - 1:
                    await asyncio.sleep(min(wait, 30.0))
                delay *= 2
                continue
            if resp.status_code >= 400:
                raise ProviderRejected(f"{resp.status_code}: {resp.text[:300]}")
            body = resp.json()
            if body.get("error"):
                last = str(body["error"])[:300]
                await asyncio.sleep(delay)
                delay *= 2
                continue
            message = (body.get("choices") or [{}])[0].get("message") or {}
            raw = str(message.get("content") or "")
            usage = body.get("usage") or {}
            return Completion(
                content=loads_object(raw),
                raw=raw,
                model=str(body.get("model") or model),
                input_tokens=int(usage.get("prompt_tokens", 0)),
                output_tokens=int(usage.get("completion_tokens", 0)),
            )
        if unreachable and unreachable == attempt + 1:
            self._down_until = time.time() + self._outage_s
        raise ProviderUnavailable(last)

    async def aclose(self) -> None:
        await self._client.aclose()
