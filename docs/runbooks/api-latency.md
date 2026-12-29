# API latency

**Alerts:** `AhanrobaApiReadLatency` (95% of GETs under 300 ms), `AhanrobaApiWriteLatency` (95% of writes under 800 ms), `AhanrobaAiAssistedLatency` (95% of campaign previews, launches and template lints under 60 s) · **Severity:** ticket

## What it means

Too many requests are slower than the SLO threshold. Streams (`*/events`), exports, search and the AI-assisted writes (campaign preview and launch, template lint) are excluded from the read and write SLIs and have their own objectives.

## Check

1. Slowest routes: Grafana **p95 latency by route**, or
   `histogram_quantile(0.95, sum by (le, http_route) (rate(http_server_request_duration_seconds_bucket{service="ahanroba-api"}[5m])))`.
2. Traces for the slow route (OTLP, `service.name=ahanroba-api`): look for long SQL spans, Core calls and Valkey waits.
3. Database: slow queries in `pg_stat_statements` on the `ahanroba` database; lock waits during long imports or bulk actions.
4. Previews and launches call the personalizer once per sample or recipient, and previews, launches and template lints call the linter per step. `ahanroba_ai_calls_total{prompt="prompts/ahanroba/personalizer"}` and the Core AI latency explain most slow previews.
5. CPU throttling: `container_cpu_cfs_throttled_periods_total` for `ahanroba-api` pods; the HPA targets 65% CPU.

## Mitigate

- Scale out: `kubectl -n ahanroba scale deploy/ahanroba-api --replicas=<n>` (the HPA will follow up), or raise `components.api.autoscaling.maxReplicas`.
- A missing index shows up as a sequential scan on a hot query; add it with a forward migration (`CREATE INDEX CONCURRENTLY`).
- Rate limits are per route family (`AHANROBA_RATE_LIMITS`); a single tenant flooding writes is visible in the audit log and can be throttled there.
- For previews, lower the sample size only as a last resort; AI slowness is better handled through [ai-degraded.md](ai-degraded.md).
