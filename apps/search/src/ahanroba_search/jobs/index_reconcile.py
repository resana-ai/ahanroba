from typing import Any

import structlog

from ahanroba_search import indexer
from ahanroba_search.container import Services
from ahanroba_search.jobs.runner import main as run_job

log = structlog.get_logger()


async def _source_count(services: Services, tenant_id: str) -> int:
    total = 0
    cursor: str | None = None
    while True:
        params: dict[str, Any] = {"tenant_id": tenant_id, "limit": 500}
        if cursor:
            params["cursor"] = cursor
        body = await services.api.call("GET", "/internal/v1/talent", params=params)
        total += len(body.get("items", []))
        cursor = body.get("next_cursor")
        if not cursor:
            return total


async def run(services: Services) -> dict[str, Any]:
    rebuilt = 0
    tenants = await services.index.tenants()
    for tenant_id in tenants:
        expected = await _source_count(services, tenant_id)
        actual = await services.index.count(tenant_id)
        if expected != actual:
            log.warning("index_drift", tenant_id=tenant_id, expected=expected, actual=actual)
            await indexer.rebuild(services, tenant_id)
            rebuilt += 1
    return {"tenants": len(tenants), "rebuilt": rebuilt}


def main() -> None:
    run_job("index_reconcile", run)


if __name__ == "__main__":
    main()
