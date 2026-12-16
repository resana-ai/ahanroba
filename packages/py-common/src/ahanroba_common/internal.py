from dataclasses import dataclass, field
from typing import Any

import httpx

from ahanroba_common.platform import TokenProvider


class ApiUnavailable(Exception):
    def __init__(self, message: str, status: int | None = None) -> None:
        super().__init__(message)
        self.status = status


class ApiRejected(Exception):
    def __init__(self, status: int, body: Any) -> None:
        super().__init__(f"api returned {status}")
        self.status = status
        self.body = body


@dataclass
class InternalApi:
    base_url: str
    tokens: TokenProvider
    transport: httpx.AsyncBaseTransport | None = None
    timeout: float = 30.0
    _client: httpx.AsyncClient | None = field(default=None, init=False)

    def _http(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(
                base_url=self.base_url, transport=self.transport, timeout=self.timeout
            )
        return self._client

    async def call(
        self, method: str, path: str, *, json: Any = None, params: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        headers = {"Authorization": f"Bearer {await self.tokens.token()}"}
        try:
            resp = await self._http().request(
                method, path, json=json, params=params, headers=headers
            )
        except httpx.HTTPError as exc:
            raise ApiUnavailable(str(exc)) from exc
        if resp.status_code >= 500:
            raise ApiUnavailable(f"api returned {resp.status_code}", resp.status_code)
        if resp.status_code >= 400:
            try:
                body: Any = resp.json()
            except ValueError:
                body = resp.text
            raise ApiRejected(resp.status_code, body)
        result: dict[str, Any] = resp.json()
        return result

    async def aclose(self) -> None:
        if self._client is not None:
            await self._client.aclose()
