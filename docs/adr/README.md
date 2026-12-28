# Architecture decision records

Each significant decision is recorded as `NNNN-title.md` with its context, the decision and its consequences. A decision is never edited after it is accepted; a later record supersedes it.

| ADR | Decision | Status |
|---|---|---|
| [0001](0001-record-architecture-decisions.md) | Record architecture decisions | Accepted |
| [0002](0002-self-hosted-core-edition.md) | Develop and test against a self-hosted Resana Core edition | Accepted |
| [0003](0003-tenant-isolation-with-postgres-rls.md) | Tenant isolation with Postgres row-level security | Accepted |
| [0004](0004-transactional-outbox-and-cloudevents.md) | Transactional outbox and CloudEvents on Kafka | Accepted |
| [0005](0005-hybrid-search-with-graceful-ai.md) | Hybrid search with AI that may fail | Accepted |
| [0006](0006-free-models-through-the-core-gateway.md) | Free OpenRouter models through the Core AI gateway outside production | Accepted |
| [0007](0007-real-stack-tests-without-mocks.md) | Test against the real stack, without mocks | Accepted |
| [0008](0008-api-contract-semantics.md) | API contract semantics and fuzzing | Accepted |
| [0009](0009-bff-sessions-and-refresh-grace.md) | Server-held sessions in the web BFF with a refresh grace window | Accepted |
| [0010](0010-complaints-and-auto-replies-from-mail-headers.md) | Spam complaints and auto-replies come from mail standards, not from AI | Accepted |
| [0011](0011-observability-as-code.md) | Observability as code | Accepted |
| [0012](0012-typescript-toolchain.md) | TypeScript toolchain for the web app | Accepted |
| [0013](0013-english-first-with-persian.md) | English first, with Persian as a full second language | Accepted |
| [0014](0014-rules-decide-what-models-only-suggest.md) | Rules decide what models only suggest | Accepted |
| [0015](0015-signed-webhooks-to-public-endpoints.md) | Signed webhooks to public endpoints only | Accepted |
| [0016](0016-resana-hire-stack.md) | Ahanroba joins the Resana Hire Stack (Tier B) | Accepted |
