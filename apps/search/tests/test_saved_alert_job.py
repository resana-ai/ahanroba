from datetime import UTC, datetime
from unittest.mock import AsyncMock, Mock

import pytest

from ahanroba_search.container import Services
from ahanroba_search.jobs.saved_search_alerts import run

pytestmark = pytest.mark.anyio


async def test_alerts_count_only_selected_people_and_confirmed_notifications() -> None:
    services = Mock(spec=Services)
    services.settings = Mock(candidate_pool=150)
    browse = AsyncMock(return_value=[object()])
    services.index = Mock(browse=browse)
    saved = {
        "tenant_id": "org_1",
        "filters": {"tag_ids": ["tag_1"], "pool_id": "pool_1"},
        "restrict_ids": ["person_1"],
        "last_alert_at": "2026-09-01T10:00:00+00:00",
    }
    items = [
        {**saved, "id": "active", "revision": "first"},
        {**saved, "id": "changed", "revision": "second"},
        {**saved, "id": "empty", "revision": "third", "restrict_ids": []},
        {**saved, "id": "network", "revision": "fourth", "scope": "network"},
        {**saved, "id": "old-api"},
    ]
    call = AsyncMock(side_effect=[{"items": items}, {"ok": True}, {"ok": False}, {"ok": True}])
    services.api = Mock(call=call)
    result = await run(services, datetime(2026, 9, 2, tzinfo=UTC))
    assert result == {"checked": 3, "alerted": 1}
    assert browse.await_count == 2
    for invocation in browse.await_args_list:
        tenant_id, filters, _ = invocation.args
        assert tenant_id == "org_1"
        assert filters.restrict_ids == {"person_1"}
        assert filters.created_after == datetime(2026, 9, 1, 10, tzinfo=UTC)
    posted = [args.kwargs["json"] for args in call.await_args_list[1:]]
    assert posted == [
        {"tenant_id": "org_1", "saved_search_id": "active", "revision": "first", "count": 1},
        {"tenant_id": "org_1", "saved_search_id": "changed", "revision": "second", "count": 1},
        {"tenant_id": "org_1", "saved_search_id": "empty", "revision": "third", "count": 0},
    ]
