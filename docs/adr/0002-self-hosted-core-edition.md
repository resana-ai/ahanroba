# 2. Develop and test against a self-hosted Resana Core edition

- Status: Accepted
- Date: 2026-10-02

## Context

Ahanroba depends on Resana Core for identity (OIDC), organisations and roles, outbound messaging (`comms`), suppression lists, approvals, document parsing, matching, the AI gateway, network profiles with consent, DSR and billing entitlements. The production Core is operated by another team and cannot be reached from developer laptops or CI. A hand-written fake of Core would drift from the real contract and would let Ahanroba pass tests that the real system fails.

## Decision

`platform/core` is a self-hosted edition of Resana Core that implements the parts of Platform API v1 that Ahanroba uses, with the same OIDC endpoints, tokens, events and rules. It runs with real Postgres, Kafka, SMTP (Mailpit and an inbound SMTP listener), ClamAV and a real AI provider. Ahanroba talks to it only through the public contract: OIDC, `/platform/v1/*` with client-credentials tokens, and `core.*` CloudEvents. The contract is documented in [`docs/core-contract.md`](../core-contract.md).

## Consequences

- `make dev`, the e2e suite and the browser tests run end to end on a laptop and in CI.
- Ahanroba code cannot reach into Core internals: services only import `ahanroba_common.platform` and the event models.
- The edition has to follow Core's contract as it evolves; contract changes land in `docs/core-contract.md` and in the e2e tests that exercise them.
