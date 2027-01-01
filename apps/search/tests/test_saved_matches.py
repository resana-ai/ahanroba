from datetime import UTC, datetime
from unittest.mock import AsyncMock, Mock

import pytest

from ahanroba_search import service
from ahanroba_search.container import Services

pytestmark = pytest.mark.anyio


@pytest.mark.parametrize(
    ("saved", "expected"),
    [
        ({}, ("tehran",)),
        ({"min_years": 3}, ()),
        ({"locations": ["shiraz"]}, ("shiraz",)),
    ],
)
async def test_alert_uses_saved_corrections_instead_of_reinstating_removed_filters(
    monkeypatch: pytest.MonkeyPatch, saved: dict[str, object], expected: tuple[str, ...]
) -> None:
    parsed = service.Parsed({"locations": ["tehran"]}, "engineer", False)
    own = AsyncMock(return_value=([], False))
    monkeypatch.setattr(service, "parse", AsyncMock(return_value=parsed))
    monkeypatch.setattr(service, "_own", own)
    since = datetime(2026, 9, 1, tzinfo=UTC)
    await service.count_matching(
        Mock(spec=Services), "org", "engineer in Tehran", saved, since.isoformat()
    )
    own.assert_awaited_once()
    assert own.await_args is not None
    applied = own.await_args.args[-1]
    assert applied.locations == expected
    assert applied.min_years == saved.get("min_years")
    assert applied.created_after == since
