from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock

import pytest

from ahanroba_api.services import admin, core
from ahanroba_common.errors import Problem
from ahanroba_common.platform import CoreUnavailable

pytestmark = pytest.mark.anyio


def context(*responses: Any) -> Any:
    return SimpleNamespace(
        session=SimpleNamespace(scalar=AsyncMock(return_value=2)),
        org_id="org_test",
        user_id="user_test",
        services=SimpleNamespace(
            settings=SimpleNamespace(
                env="test", shared_core_url=None, ecosystem_mcp_url=None, kadr_api_url=None
            ),
            redis=SimpleNamespace(get=AsyncMock(return_value=None), set=AsyncMock()),
            platform=SimpleNamespace(entitlements=AsyncMock(side_effect=list(responses))),
        ),
    )


async def test_builtin_allowances_are_visible_without_claiming_a_subscription() -> None:
    ctx = context(*[{"plan": None, "entitlements": {}} for _ in range(7)])
    usage = await admin.usage(ctx)
    assert usage["plan"] is None
    for label, key, expected in (
        ("network_views", "network_views_per_month", 200),
        ("network_requests", "network_requests_per_month", 50),
        ("campaign_emails", "campaign_emails_per_month", 2000),
        ("active_campaigns", "active_campaigns", 5),
        ("missions", "missions_per_month", 5),
        ("saved_search_alerts", "saved_search_alerts", 20),
    ):
        item = usage[label]
        assert item["limit"] == expected
        assert item["builtin"] is True
        assert item["limit"] == await core.entitlement(ctx.services, ctx.org_id, f"ahanroba:{key}")
    assert usage["sms_segments"]["metered"] is True
    assert usage["records"]["limit"] is None


async def test_zero_is_a_real_limit_and_partial_plans_use_defaults_per_field() -> None:
    ctx = context(
        {
            "plan": "sample",
            "seats": 3,
            "entitlements": {
                "ahanroba:missions_per_month": 0,
                "ahanroba:active_campaigns": 6,
                "ahanroba:saved_search_alerts": True,
            },
        }
    )
    usage = await admin.usage(ctx)
    assert usage["missions"]["limit"] == 0
    assert usage["missions"]["ratio"] is None
    assert not usage["missions"]["builtin"]
    assert usage["active_campaigns"]["ratio"] == 0.333
    assert not usage["active_campaigns"]["builtin"]
    assert usage["saved_search_alerts"]["limit"] == 20
    assert usage["saved_search_alerts"]["builtin"]
    assert usage["seats"] == 3


async def test_temporary_outage_cannot_cache_the_default_as_a_plan() -> None:
    ctx = context(
        CoreUnavailable("private upstream error"),
        {"plan": "restored", "entitlements": {"ahanroba:missions_per_month": 9}},
    )
    first = await admin.usage(ctx)
    assert first["plan_unavailable"] is True
    assert first["missions"]["builtin"] is False
    assert first["missions"]["limit"] is None
    assert first["seats"] is None
    ctx.services.redis.set.assert_not_called()
    second = await admin.usage(ctx)
    assert second["plan_unavailable"] is False
    assert second["missions"]["limit"] == 9
    assert not second["missions"]["builtin"]
    assert second["plan"] == "restored"


async def test_shared_limits_follow_expiry_renewal_and_failure_without_cached_grants() -> None:
    key = "ahanroba:missions_per_month"
    active = {
        "status": "active",
        "org_id": "org_test",
        "product": "ahanroba",
        "plan": "agency",
        "plan_id": "ahanroba-agency",
        "entitlements": {key: 20},
    }
    ctx = context(
        active,
        {**active, "status": "inactive"},
        {**active, "current_period_end": "2023-01-01T00:00:00Z"},
        {**active, "entitlements": {}},
        CoreUnavailable("internal only"),
        active,
    )
    assert (await admin.usage(ctx))["plan"] == "ahanroba-agency"
    for _ in range(3):
        assert await core.entitlement(ctx.services, ctx.org_id, key) == 0
    with pytest.raises(Problem) as blocked:
        await core.entitlement(ctx.services, ctx.org_id, key)
    assert blocked.value.status == 503
    assert await core.entitlement(ctx.services, ctx.org_id, key) == 20
    ctx.services.redis.get.assert_not_called()
    ctx.services.redis.set.assert_not_called()


@pytest.mark.parametrize(
    "error",
    [
        {"org_id": "other"},
        {"product": "other"},
        {"current_period_end": "bad"},
        {"entitlements": None},
    ],
)
async def test_foreign_or_malformed_contracts_are_not_quota(error: dict[str, Any]) -> None:
    ctx = context({"plan": "agency", "status": "active", "entitlements": {}, **error})
    with pytest.raises(Problem) as failure:
        await core.entitlement(ctx.services, ctx.org_id, "ahanroba:records", 20000)
    assert failure.value.status == 503
