import json
from types import SimpleNamespace
from typing import Any

import httpx
import pytest

from ahanroba_api.events import consumers
from ahanroba_api.services import core
from ahanroba_common.platform import CoreError, PlatformClient

pytestmark = pytest.mark.anyio


class Tokens:
    async def token(self) -> str:
        return "t"


class Cache:
    def __init__(self) -> None:
        self.items: dict[str, str] = {}

    async def get(self, key: str) -> str | None:
        return self.items.get(key)

    async def set(self, key: str, value: str, ex: int) -> None:
        self.items[key] = value

    async def delete(self, *keys: str) -> None:
        for key in keys:
            self.items.pop(key, None)


def services(status: int) -> Any:
    def answer(_: httpx.Request) -> httpx.Response:
        return httpx.Response(status, json={"detail": "subscription for ahanroba not found"})

    platform = PlatformClient(
        "http://core/platform/v1", Tokens(), transport=httpx.MockTransport(answer)
    )
    return SimpleNamespace(
        platform=platform,
        redis=Cache(),
        settings=SimpleNamespace(
            env="test", shared_core_url=None, ecosystem_mcp_url=None, kadr_api_url=None
        ),
    )


async def test_a_company_without_a_plan_gets_the_built_in_allowances() -> None:
    assert await core.entitlement(services(404), "org_1", "ahanroba:missions_per_month", 5) == 5


async def test_uncatalogued_shared_core_never_grants_a_standalone_allowance() -> None:
    shared = services(404)
    shared.settings.shared_core_url = "http://shared.test"
    assert await core.entitlement(shared, "org_1", "ahanroba:missions_per_month", 5) == 0
    shared.settings.shared_core_url = None
    shared.settings.env = "prod"
    assert await core.entitlement(shared, "org_1", "ahanroba:missions_per_month", 5) == 0


async def test_a_refused_entitlement_call_is_not_hidden() -> None:
    with pytest.raises(CoreError):
        await core.entitlements(services(403), "org_1")


async def test_a_notification_carries_the_key_core_requires() -> None:
    seen: list[httpx.Request] = []

    def answer(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(202, json={})

    platform = PlatformClient(
        "http://core/platform/v1", Tokens(), transport=httpx.MockTransport(answer)
    )
    await platform.notify({"user_ids": ["usr_1"]}, org_id="org_1", key="ntf_1:usr_1")
    assert seen[0].headers["idempotency-key"] == "ntf_1:usr_1"
    assert json.loads(seen[0].content) == {"user_ids": ["usr_1"]}


@pytest.mark.parametrize(
    "event", ["core.member.added", "core.member.removed", "core.member.role_changed"]
)
async def test_a_membership_change_ends_the_cached_role_at_once(event: str) -> None:
    service = services(200)
    for key in ("members:org_1", "authz:usr_1:org_1", "authz:usr_2:org_1"):
        await service.redis.set(key, "cached", ex=60)
    handler = consumers.HANDLERS[event]
    await handler(service, None, "org_1", {"org_id": "org_1", "user_id": "usr_1"})  # type: ignore[arg-type]
    assert set(service.redis.items) == {"authz:usr_2:org_1"}
