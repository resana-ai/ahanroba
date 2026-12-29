# Unparseable events

**Alert:** `AhanrobaUnparseableEvents` · **Severity:** ticket

## What it means

A consumer received a message that is not a valid CloudEvents 1.0 JSON envelope and skipped it (`event_unparseable` in the logs, `ahanroba_events_handled_total{outcome="unparseable"}`). Skipped messages are not processed at all.

## Check

1. Topic and offset are in the `event_unparseable` log line. Read the raw message with the Kafka tooling of the cluster.
2. Which producer wrote it: the public topics are written only by `ahanroba-api` through the outbox; `core.*` topics only by Resana Core. The JSON Schemas of the public events are in [`contracts/events/`](../../contracts/events/).
3. A schema change in Core is the usual cause; compare with the Core contract in [`docs/core-contract.md`](../core-contract.md).

## Mitigate

- Ask the producing team to fix the envelope; re-publish the affected events from their outbox once fixed.
- If the events matter (for example `core.contact.unsubscribed`), reconcile afterwards: re-run `recompute_contactability` for the affected tenants.
