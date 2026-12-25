from typing import Any

import pytest

from ahanroba_api.events.consumers import _dsr
from ahanroba_api.events.privacy_request import request_id

pytestmark = pytest.mark.anyio


async def test_routing_and_receipts_precede_all_contact_and_storage_access() -> None:
    unavailable: Any = object()
    data: dict[str, Any] = {
        "dsr_id": "dsrr_1",
        "kind": "delete",
        "subject": {"user_id": "usr_1", "phones": ["+989120000001"]},
    }

    async def deliver(**changes: Any) -> None:
        request = {**data, **changes}
        await _dsr(unavailable, unavailable, None, request)

    for products in (None, [], ["other"], "ahanroba", ["ahanroba", 1]):
        await deliver(products=products)
    await deliver(product="other", products=["ahanroba"])
    for invalid in (None, 1, "", "..", "a/b", "a%2F", "#x", "dsrr_1?x", "x" * 65):
        for kind in ("access", "delete"):
            with pytest.raises(ValueError, match="request identifier"):
                await deliver(dsr_id=invalid, kind=kind)
    for invalid_subject in (None, {"user_id": ".."}, {"phones": "012"}, {"emails": [1]}):
        with pytest.raises(ValueError, match="data request"):
            await deliver(subject=invalid_subject)
    with pytest.raises(ValueError, match="request kind"):
        await deliver(kind="unknown")
    assert request_id(data) == "dsrr_1"
    assert request_id({**data, "dsr_id": "legacy-1.2", "products": ["ahanroba"]}) == "legacy-1.2"
