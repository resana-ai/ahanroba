# Preference page availability

**Alert:** `AhanrobaPreferencesAvailability` · **SLO:** 99.95% of `/v1/public/*` requests answer without a 5xx · **Severity:** page on fast burn

## What it means

People who received a message cannot reliably open their preference page, unsubscribe in one tap, request their data or ask for a fresh link. This is the most sensitive surface of the product: an opt-out that fails is a legal and trust problem, so the objective is stricter than the rest of the API.

## Check

1. Which endpoint fails: `sum by (http_route, http_response_status_code) (rate(http_server_request_duration_seconds_count{service="ahanroba-api",http_route=~"/v1/public/.*",http_response_status_code=~"5.."}[5m]))`.
2. One-tap unsubscribe (`POST /v1/public/preferences/{token}/unsubscribe`, also used by `List-Unsubscribe-Post`) calls Core to suppress the contact. Look for `suppress_failed` in `ahanroba-api` logs.
3. OTP sending (`/otp`) depends on Core comms; data requests (`/data-request`) depend on Core DSR.
4. The web page itself is `/p/{token}` on `ahanroba-web`; check `kubectl -n ahanroba logs deploy/ahanroba-web --since=15m`.

## Mitigate

- An opt-out must never be lost. If Core suppression fails, the API still records the `ContactPreference` row and stops enrollments; replay the suppression once Core is back by re-running `recompute_contactability`: `kubectl -n ahanroba create job --from=cronjob/ahanroba-recompute-contactability recompute-now`.
- A bad release: roll back as in [api-availability.md](api-availability.md).
- If tokens fail to verify after a key rotation, restore the previous `AHANROBA_CONTACT_MASTER_KEY` in Vault; tokens already in inboxes must keep working.

## Afterwards

Postmortem within five working days, including how many opt-outs were affected and confirmation that each was honoured.
