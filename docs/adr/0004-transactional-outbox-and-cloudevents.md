# 4. Transactional outbox and CloudEvents on Kafka

- Status: Accepted
- Date: 2026-10-03

## Context

Imports, missions, re-indexing, exports and public notifications must follow a database change reliably. Publishing to Kafka inside a request either loses the event when the publish fails after commit, or publishes an event for a transaction that later rolls back.

## Decision

Services write events to an `outbox_events` table in the same transaction as the change. The API worker relays the outbox to Kafka (Redpanda in development) in creation order with `acks=all` and an idempotent producer, marking rows as published. Every event is a CloudEvents 1.0 JSON envelope with a `tenantid` extension. Public events (`ahanroba.talent.imported`, `ahanroba.shortlist.ready`, `ahanroba.campaign.replied`) have JSON Schemas in `contracts/events/`, generated from the event models and checked in CI. Internal work items use `ahanroba-int.*` topics. Consumers commit offsets only after their handler succeeds, retry with backoff, and are idempotent.

## Consequences

- Delivery is at least once; every handler has to tolerate duplicates.
- A Kafka outage delays effects but never loses them; it pages through `AhanrobaOutboxPublishFailing`.
- The import and agent workers never publish; they report back through the API's internal endpoints, so the outbox stays the single source of events.
