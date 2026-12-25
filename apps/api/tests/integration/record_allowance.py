from typing import Any


class RecordPlan:
    """A disposable workspace with only the record allowance needed for capture."""

    async def entitlements(self, org_id: str) -> dict[str, Any]:
        return {
            "product": "ahanroba",
            "org_id": org_id,
            "status": "active",
            "plan": "ahanroba-recruiter",
            "entitlements": {"ahanroba:records": 20_000},
        }
