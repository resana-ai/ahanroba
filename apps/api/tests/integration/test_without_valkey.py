"""Valkey away: what people do on the pages goes on and is still done once; reads of an assistant
go on; its change, which only the shared memory keeps from happening twice, is refused."""

from typing import Any

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from redis.asyncio import Redis

from ahanroba_common.spare import OwnStore, Spare

from .test_every_tool import ORG, app

pytestmark = [pytest.mark.integration, pytest.mark.anyio]
__all__ = ["app"]


async def test_the_page_goes_on_and_only_an_agents_change_is_refused(app: FastAPI) -> None:
    services = app.state.services
    services.redis = Spare(Redis.from_url("redis://127.0.0.1:1/0"), OwnStore())
    headers = {"authorization": "Bearer person", "x-resana-org": ORG, "accept-language": "fa"}
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:

        async def pools() -> list[str]:
            listed = await client.get("/v1/pools", headers=headers)
            assert listed.status_code == 200, listed.text
            found = listed.json()
            return [p["name"] for p in (found if isinstance(found, list) else found["items"])]

        async def tool(called: str, /, **arguments: Any) -> dict[str, Any]:
            answer = await client.post(
                "/mcp",
                headers={
                    **headers,
                    "accept": "application/json, text/event-stream",
                    "idempotency-key": "k1",
                },
                json={
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "tools/call",
                    "params": {"name": called, "arguments": arguments},
                },
            )
            assert answer.status_code == 200, answer.text
            return dict(answer.json()["result"])

        keyed = {**headers, "idempotency-key": "pools-one"}
        first = await client.post("/v1/pools", json={"name": "حسابدارها"}, headers=keyed)
        assert first.status_code == 201, first.text
        again = await client.post("/v1/pools", json={"name": "حسابدارها"}, headers=keyed)
        assert again.json()["id"] == first.json()["id"]
        assert (await pools()).count("حسابدارها") == 1

        assert not (await tool("list_pools")).get("isError")
        said = await tool("create_pool", name="استخر دستیار")
        assert "nothing was done" in said["content"][0]["text"]
        assert "استخر دستیار" not in await pools()

        ready = await client.get("/readyz")
        assert ready.json()["valkey"] == "unavailable"
