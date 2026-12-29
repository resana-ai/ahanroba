# Webhook backlog

**Alert:** `AhanrobaWebhookBacklog` · **Severity:** ticket

## What it means

`ahanroba-api-worker` sends webhook deliveries to the HTTPS endpoints organisations registered in **Settings → Webhooks**. A delivery has been due for longer than `observability.alerts.webhookBacklogSeconds` (ten minutes by default) without being attempted, so the delivery loop is stuck or cannot keep up. One customer's endpoint failing does not raise this alert: failed attempts are rescheduled with back-off and are not due in the meantime.

## Check

1. Logs: `kubectl -n ahanroba logs deploy/ahanroba-api-worker --since=15m | grep -E 'webhook_delivery_loop_failed|webhook_attempt_failed'`.
2. Backlog: `SELECT count(*), min(next_attempt_at) FROM webhook_deliveries WHERE status = 'pending' AND next_attempt_at <= now();` on the `ahanroba` database.
3. Outcomes: `sum by (outcome) (rate(ahanroba_webhook_deliveries_total[15m]))`. Nothing at all means the loop is not running; mostly `retry` means receivers are failing.
4. Network policy: `ahanroba-webhook-egress` must allow the worker out to the internet on the ports in `networkPolicy.webhookEgress.ports`.

## Mitigate

- Restart the worker if the loop is wedged: `kubectl -n ahanroba rollout restart deploy/ahanroba-api-worker`. Claimed deliveries are leased for two minutes and are picked up again after a restart.
- If the backlog grows because of volume, scale the API worker; each replica claims its own batch with `SKIP LOCKED`.
- Do not delete pending rows. An organisation can resend a failed delivery from its delivery log, and an endpoint that keeps failing for three days or answers `410 Gone` is turned off with a notice to its admins.

## Afterwards

A ticket with the backlog peak and how long deliveries were late.
