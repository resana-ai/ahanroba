# 7. Test against the real stack, without mocks

- Status: Accepted
- Date: 2026-10-05

## Context

Most of Ahanroba's risk sits between components: RLS policies, the outbox, consumers, Core's OIDC and comms, inbound mail, search indexing and AI behaviour. Unit tests with mocked clients pass while those integrations break.

## Decision

Behaviour is tested against real components. `tests/e2e/stack.py` starts Postgres, Valkey, Redpanda, OpenSearch, Qdrant, SeaweedFS S3, Mailpit and ClamAV in Docker, runs every service (Core, API, workers, search, import, agent) as a real process, and drives them through public HTTP, SMTP and the browser. Personas sign up through Core's HTML pages, read real emails in Mailpit and reply through the inbound SMTP listener. Schemathesis fuzzes the API from its OpenAPI document with all checks. Playwright drives the built web app with axe checks. Unit tests cover pure logic only (domain rules, normalisation, the lexicon, metrics, event schemas). Where an upstream failure cannot be produced on demand, a test replays the recorded upstream response through a real local HTTP server rather than patching code. Coverage is measured across the test run and the service subprocesses together (`patch = ["subprocess"]`), and the 85% gate (95% for `domain/`) applies to Ahanroba's own code in `apps/` and `packages/`. The self-hosted Core edition is exercised by the same tests but is not part of the gate, because it stands in for another team's product.

## Consequences

- Tests are slower and need Docker; CI runs them in a dedicated job.
- A green run means the product works, not that mocks agree with each other.
- Tests that need AI depend on the free model quota (see ADR 0006).
