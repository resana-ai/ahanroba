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
    "event",
    [
        "core.org.membership_changed",
        "core.member.added",
        "core.member.removed",
        "core.member.role_changed",
    ],
)
async def test_a_membership_change_ends_the_cached_role_at_once(event: str) -> None:
    service = services(200)
    for key in ("members:org_1", "authz:usr_1:org_1", "authz:usr_2:org_1"):
        await service.redis.set(key, "cached", ex=60)
    handler = consumers.HANDLERS[event]
    await handler(service, None, "org_1", {"org_id": "org_1", "user_id": "usr_1"})  # type: ignore[arg-type]
    assert set(service.redis.items) == {"authz:usr_2:org_1"}


@pytest.mark.parametrize(
    ("selected", "expected"),
    [
        (None, ["in_app", "email"]),
        (["in_app"], ["in_app"]),
        (["email"], ["email"]),
        (["push"], []),
        ([], []),
    ],
)
async def test_bundled_approval_respects_choices_and_current_membership(
    monkeypatch: pytest.MonkeyPatch,
    selected: list[str] | None,
    expected: list[str],
) -> None:
    from ahanroba_api.domain.org_settings import UserSettings

    service = services(200)
    delivered: list[dict[str, Any]] = []

    async def members(org: str) -> list[dict[str, str]]:
        assert org == "org_1"
        return [
            {"user_id": "owner", "role": "owner"},
            {"user_id": "viewer", "role": "viewer"},
            {"user_id": "inactive", "role": "admin", "status": "inactive"},
        ]

    async def preferences(session: Any, tenant: str, user: str) -> tuple[UserSettings, int]:
        assert tenant == "org_1"
        assert user == "owner"
        settings = UserSettings()
        if selected is not None:
            settings = UserSettings.model_validate(
                {"notifications": {"campaign_pending_approval": selected}}
            )
        return settings, 1

    async def notify(payload: dict[str, Any], *, org_id: str, key: str) -> None:
        assert org_id == "org_1"
        assert key == "ntf_1:owner"
        delivered.append(payload)

    monkeypatch.setattr(consumers, "user_settings", preferences)
    service.platform = SimpleNamespace(org_members=members, notify=notify)
    handler = consumers.HANDLERS["ahanroba.notification.requested"]
    request: dict[str, Any] = {
        "notification_id": "ntf_1",
        "user_ids": ["owner", "viewer", "inactive", "former"],
        "kind": "campaign_pending_approval",
        "message": {
            "key": "campaign_pending_approval",
            "params": {"name": "Engineering", "included": 1, "excluded": 0},
        },
        "link": "/approvals",
    }
    await handler(service, None, "org_1", {**request, "link": "/other"})  # type: ignore[arg-type]
    assert not delivered
    await handler(service, None, "org_1", request)  # type: ignore[arg-type]
    assert len(delivered) == int(bool(expected))
    if expected:
        assert delivered[0]["channels"] == expected
        assert delivered[0]["user_ids"] == ["owner"]
        assert delivered[0]["title"] == "Campaign “Engineering” is waiting for your approval"

    delivered.clear()
    service.settings.shared_core_url = "https://core.example"
    await handler(service, None, "org_1", {**request, "user_ids": ["owner"]})  # type: ignore[arg-type]
    assert delivered[0]["topic"] == "approval_requested"
    assert "channels" not in delivered[0]
