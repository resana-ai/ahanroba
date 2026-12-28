# 15. Signed webhooks to public endpoints only

- Status: Accepted
- Date: 2026-10-21

## Context

Organisations want Ahanroba's events in their own systems: an ATS that should learn when someone becomes interested, a warehouse that counts replies. They can read the public events from Kafka only inside Resana. Webhooks reach them anywhere, but they turn the API worker into an HTTP client whose targets customers choose, which invites server-side request forgery against the cluster and cloud metadata, and they need a way for receivers to trust what arrives.

## Decision

- **Payloads** are the public CloudEvents exactly as they are on the bus, so webhook receivers and Kafka consumers share one contract in `contracts/events/`. They carry ids, stages and counts, never names or contact details.
- **Signatures** follow [Standard Webhooks](https://www.standardwebhooks.com/): `webhook-id` is the event id (stable across retries), `webhook-timestamp`, and `webhook-signature` as `v1,` plus base64 HMAC-SHA256 over `id.timestamp.body`. Secrets are 32 random bytes shown once, stored encrypted per tenant, and a rotation signs with both keys for 24 hours.
- **Delivery** is at least once from the API worker: a consumer on the public topics writes one row per subscribed endpoint, and a loop claims due rows with `SKIP LOCKED` and a two-minute lease, sends with a ten-second timeout, and backs off over about a day. `2xx` delivers, `410 Gone` turns the endpoint off, and three days of failures turn it off with a notice to the organisation's admins.
- **Targets** must be `https` without credentials. Private, loopback, link-local, CGNAT and reserved names or addresses are refused when saved. On every attempt the host is resolved again; if any address is not public the attempt fails, otherwise the worker connects to the checked address with TLS verified for the hostname, follows no redirects and ignores proxy settings. The `ahanroba-webhook-egress` NetworkPolicy lets only the API worker out, only on port 443 and never to private ranges. `AHANROBA_WEBHOOKS_ALLOW_PRIVATE_TARGETS` relaxes the checks for development and tests only.

## Consequences

- Receivers can verify deliveries with any Standard Webhooks library and deduplicate by `webhook-id`; ordering is not guaranteed, so they should use the event `time`.
- A customer endpoint that is slow or down costs a bounded amount of worker time and never blocks other organisations' deliveries.
- Endpoints on private networks need a public HTTPS front door; that is deliberate.
- New public events become subscribable by adding them to `PUBLIC_EVENTS` and the `SubscribableEvent` schema, which a unit test keeps in step.
