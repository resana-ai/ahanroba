from datetime import UTC, datetime
from typing import Any

import structlog

from ahanroba_search.container import Services
from ahanroba_search.jobs.runner import main as run_job
from ahanroba_search.service import SensitiveRejected, count_matching

log = structlog.get_logger()
SATURDAY = 5


async def run(services: Services, now: datetime | None = None) -> dict[str, Any]:
    current = now or datetime.now(UTC)
    cadences = ["daily"] + (["weekly"] if current.weekday() == SATURDAY else [])
    alerted = checked = 0
    for cadence in cadences:
        body = await services.api.call(
            "GET", "/internal/v1/saved-searches", params={"alert": cadence}
        )
        for saved in body.get("items", []):
            if saved.get("scope") == "network" or not saved.get("revision"):
                continue
            checked += 1
            try:
                count = await count_matching(
                    services,
                    saved["tenant_id"],
                    saved.get("query_text") or "",
                    dict(saved.get("filters") or {}),
                    saved.get("last_alert_at"),
                    restrict_ids=saved.get("restrict_ids"),
                )
            except SensitiveRejected:
                log.warning("saved_search_sensitive", saved_search_id=saved["id"])
                continue
            result = await services.api.call(
                "POST",
                "/internal/v1/saved-searches/alerted",
                json={
                    "tenant_id": saved["tenant_id"],
                    "saved_search_id": saved["id"],
                    "count": count,
                    "revision": saved["revision"],
                },
            )
            if count and result.get("ok"):
                alerted += 1
    return {"checked": checked, "alerted": alerted}


def main() -> None:
    run_job("saved_search_alerts", run)


if __name__ == "__main__":
    main()
