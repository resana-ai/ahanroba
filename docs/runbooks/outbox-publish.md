# Outbox cannot publish

**Alert:** `AhanrobaOutboxPublishFailing` · **Severity:** page

## What it means

`ahanroba-api-worker` relays the transactional outbox (`OutboxEvent` rows) to Kafka. It has failed to publish for ten minutes and published nothing. Writes still succeed, because events are stored in the same transaction, but nothing downstream happens: imports do not start, missions do not run, the search index goes stale, and `ahanroba.campaign.replied` and the other public events are delayed.

## Check

1. Logs: `kubectl -n ahanroba logs deploy/ahanroba-api-worker --since=15m | grep -E 'outbox_waits|outbox_event_held|outbox_event_set_aside|outbox_relay_failed'`.
2. Kafka: broker health in the `kafka` namespace, topic existence (`ahanroba.talent`, `ahanroba.shortlist`, `ahanroba.campaign`, `ahanroba.pool`, `ahanroba-int.*`) and ACLs for the client.
3. Network policy: egress to the `kafka` namespace on 9092 must be allowed (`ahanroba-egress`).
4. Backlog size: `SELECT count(*), min(created_at) FROM outbox WHERE published_at IS NULL;` on the `ahanroba` database.

## Mitigate

- Restore Kafka connectivity; the relay retries every 0.5 s and drains the backlog in order, 200 rows at a time, without duplicates beyond at-least-once delivery (consumers are idempotent).
- If one row is poison (it fails while others would succeed), its `attempts` keeps growing: inspect it with `SELECT id, topic, attempts FROM outbox WHERE published_at IS NULL ORDER BY created_at LIMIT 5;`. Fix the cause; do not delete rows.
- Restart the worker if the producer is wedged: `kubectl -n ahanroba rollout restart deploy/ahanroba-api-worker`.

## Afterwards

Postmortem, including the backlog peak and how long downstream effects were delayed.

## Set aside

An event, answer or audit entry that the receiver refuses for good (Core answers 403, 404 or 422, or it is too large for Kafka) is set aside so that the others go on. It keeps its content and a mark in the column `refused` of `outbox`. While Core or Kafka is away nothing is set aside: the rows wait and are sent in order when it is back.

| Mark | What it is | State | Alert |
| --- | --- | --- | --- |
| `entry` | anything else | closed until you send it again | `AhanrobaOutboxRefused` (ticket) |
| `deletion` | about the deletion or export of a person's data | a request, or our answer to it, stays open and is tried again every minute; an audit entry waits for you | `AhanrobaDeletionOpen` (page) |

`AhanrobaOutboxWaiting` (page) rings when a row without a mark waits too long, `AhanrobaOutboxMeasureMissing` (ticket) when nobody measures. The API reads the numbers from the database (`ahanroba_outbox_refused`, `ahanroba_outbox_oldest_waiting_seconds`), so they survive a restart.

Find the rows:

```sql
SELECT id, topic, key, refused, created_at, published_at IS NULL AS open
FROM outbox WHERE refused IS NOT NULL ORDER BY created_at;
```

The reason is in the log of the time, under the id of the row. Remove the cause first (the company removed the product, a scope is missing, a fault in our code). Then send the row again:

```sql
UPDATE outbox SET refused = NULL, published_at = NULL WHERE id = '...';
```

If it is refused again, the mark comes back. Never delete a row with the mark `deletion`: the person's request is not finished. If the company no longer exists in Core, write that down with the ticket and clear the mark.

The topic `incoming` holds events of the bus that the API's worker could not handle five times; `type` is the topic they came from. An event that the search, import or agent worker could not handle goes to `<topic>.dlq`, and the API's worker keeps it here under its own topic; sent again, it goes back to that worker. If such a row is about a deletion (a person who must leave the search index), its mark stays, and rings, until you have seen in the worker's log that it is done and clear the mark yourself (`UPDATE outbox SET refused = NULL WHERE id = 'in_...' AND published_at IS NOT NULL;`).

Before you go back to the version without the mark, finish the open rows: the step back closes the rows only this version can work on, and keeps them.
