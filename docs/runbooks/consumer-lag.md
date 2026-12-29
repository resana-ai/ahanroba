# Consumer lag

**Alert:** `AhanrobaConsumerLag` · **Severity:** ticket

## What it means

A consumer group is more than `observability.alerts.consumerLagThreshold` (default 1000) messages behind for 15 minutes. Groups: `ahanroba-api` (all `core.*` topics and `ahanroba-int.exports`), `ahanroba-search` (`ahanroba.talent`, `ahanroba-int.index`), `ahanroba-import` (`ahanroba-int.imports`) and `ahanroba-agent` (`ahanroba-int.missions`).

## Impact by group

- `ahanroba-api` behind on `core.message`: replies, delivery receipts and unsubscribes are applied late. The spec requires a reply to stop the person's sequence within 2 minutes (p95) and an opt-out within 60 s (p99); this lag breaks both.
- `ahanroba-api` behind on `core.profile`: network references are removed late after a visibility change (5 minutes, p99).
- `ahanroba-search`: new and edited records are not searchable yet.
- `ahanroba-import`, `ahanroba-agent`: imports and missions wait.

## Check

1. KEDA: `kubectl -n ahanroba get scaledobject` and `kubectl -n ahanroba describe hpa keda-hpa-ahanroba-<component>`; is the deployment already at `maxReplicas`?
2. Handler errors: [consumer-retries.md](consumer-retries.md). A handler that fails forever blocks its partition.
3. Throughput: `sum by (group) (rate(ahanroba_events_handled_total{outcome="ok"}[5m]))`.

## Mitigate

- Raise `components.<name>.keda.maxReplicas` (up to the partition count of the topic).
- Fix or roll back a slow handler.
- For `ahanroba-search`, a full rebuild (`POST /internal/v1/index/rebuild`) can be faster than draining a very large backlog.
