# API availability

**Alert:** `AhanrobaApiAvailability` · **SLO:** 99.9% of `ahanroba-api` requests answer without a 5xx · **Severity:** page on fast burn, ticket on slow burn

## What it means

The error budget of the API is burning faster than the SLO allows. The SLI is `http_server_request_duration_seconds_count{service="ahanroba-api"}` split by `http_response_status_code=~"5.."`.

## Impact

The web app shows error toasts and empty pages; MCP clients get failures; the public preference endpoints may be affected too (they have their own, stricter alert).

## Check

1. Which routes fail: in Grafana, **Server errors per second** grouped by `http_route`, or
   `sum by (http_route, http_response_status_code) (rate(http_server_request_duration_seconds_count{service="ahanroba-api",http_response_status_code=~"5.."}[5m]))`.
2. Readiness: `kubectl -n ahanroba get pods -l app.kubernetes.io/component=api` and `kubectl -n ahanroba exec deploy/ahanroba-api -- python -c "import urllib.request;print(urllib.request.urlopen('http://localhost:8000/readyz').read())"`. `postgres` or `valkey` reported as `unavailable` points at the data layer.
3. Logs: `kubectl -n ahanroba logs deploy/ahanroba-api --since=15m | grep '"level": "error"'`. Problem responses carry a `request_id`; follow it in traces.
4. Dependencies: Core (`resana-core.core.svc:8090/readyz`), the CNPG cluster (`kubectl -n ahanroba get cluster ahanroba-pg`), the pooler, and Valkey.
5. Recent change: `helm -n ahanroba history ahanroba` and the last migration Job logs.

## Mitigate

- A bad release: `helm -n ahanroba rollback ahanroba <previous revision>`. Migrations are expand/contract, so the previous version still runs on the new schema.
- Database saturation: check `cnpg_backends_total` and pooler wait time; scale the pooler (`postgres.pooler.instances`) before raising `max_connections`.
- Core outage: the API degrades AI and network features on its own; contact the Core on-call if `/platform/v1` calls fail.
- Pod churn or OOM: raise `components.api.resources.limits.memory` and redeploy.

## Afterwards

Write the postmortem for any `page`. Add a regression test for the failing route in `tests/e2e`.
