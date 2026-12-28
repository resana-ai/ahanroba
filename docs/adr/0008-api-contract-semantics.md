# 8. API contract semantics and fuzzing

- Status: Accepted
- Date: 2026-10-07

## Context

The API is public (`/v1`), used by the web app, MCP clients and customer integrations. Ambiguous semantics around retries, concurrent edits and errors produce duplicate campaigns or lost edits.

## Decision

- Errors are RFC 9457 problem documents with stable `type` URIs; every documented status appears in the OpenAPI document, including `405` with `Allow`.
- Every unsafe `POST` accepts `Idempotency-Key` (IETF draft semantics): a replay returns the stored response with `Idempotent-Replayed: true`; the same key with a different body is `422`.
- Editable resources return an `ETag`; `PATCH` and `PUT` require `If-Match` and answer `428` without it and `412` when stale. `PATCH` bodies are JSON Merge Patch (RFC 7396), where `null` resets a field.
- State conflicts (launching a campaign that awaits approval, steps closer than the minimum gap) are `409`; validation is `422`.
- Inputs are strict: booleans and integers are not coerced from strings, text rejects NUL and unpaired surrogates, ids follow the prefixed ULID pattern, and limits are declared in the schema.
- Rate limits are named and configurable, and returned in `RateLimit-*` headers.
- Schemathesis runs with every check against a running stack in CI, and the OpenAPI document and the web client types are regenerated and diffed in CI.

## Consequences

- Clients can retry safely and resolve edit conflicts deterministically.
- New endpoints must declare their problems and limits, or the contract job fails.
