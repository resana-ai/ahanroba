# Runbooks

One runbook per alert. Every alert in `deploy/helm/ahanroba/templates/slo.yaml` and `prometheusrule.yaml` links here through its `runbook` annotation.

| Alert | Severity | Runbook |
|---|---|---|
| `AhanrobaApiAvailability` | page · ticket | [api-availability.md](api-availability.md) |
| `AhanrobaApiReadLatency` · `AhanrobaApiWriteLatency` · `AhanrobaAiAssistedLatency` | ticket | [api-latency.md](api-latency.md) |
| `AhanrobaPreferencesAvailability` | page · ticket | [preferences-availability.md](preferences-availability.md) |
| `AhanrobaSearchAvailability` | page · ticket | [search-availability.md](search-availability.md) |
| `AhanrobaSearchLatency` | ticket | [search-latency.md](search-latency.md) |
| `AhanrobaImportParseSuccess` | ticket | [import-parse-success.md](import-parse-success.md) |
| `AhanrobaOutboxPublishFailing` | page | [outbox-publish.md](outbox-publish.md) |
| `AhanrobaWebhookBacklog` | ticket | [webhook-backlog.md](webhook-backlog.md) |
| `AhanrobaConsumerLag` | ticket | [consumer-lag.md](consumer-lag.md) |
| `AhanrobaConsumerRetrying` | ticket | [consumer-retries.md](consumer-retries.md) |
| `AhanrobaUnparseableEvents` | ticket | [unparseable-events.md](unparseable-events.md) |
| `AhanrobaAiDegraded` | ticket | [ai-degraded.md](ai-degraded.md) |

Conventions used below: the release is `ahanroba` in namespace `ahanroba`, so deployments are `ahanroba-api`, `ahanroba-api-worker`, `ahanroba-search`, `ahanroba-search-worker`, `ahanroba-import`, `ahanroba-agent` and `ahanroba-web`. Logs are JSON with personal data already scrubbed; search them by `event`. The Grafana dashboard is **Ahanroba overview** (`uid: ahanroba-overview`). After every `page` incident, write a blameless postmortem in [`../postmortems/`](../postmortems/) within five working days.

Not an alert: [backup, restore and rollback](backup-restore-rollback.md).
