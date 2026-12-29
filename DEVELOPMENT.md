# Developing Ahanroba

[Product overview](README.md) · [Installation](docs/guide/en/deployment.md) · [API and tool inventory](docs/guide/en/interfaces.md)

## About Ahanroba

Ahanroba is a sourcing tool and a talent CRM. It turns years of CVs scattered across mailboxes, folders, spreadsheets and old ATS exports into one searchable talent bank in which every record knows where it came from and whether the person may be contacted. From there it runs outreach as consented, personalised conversations that belong to the organisation and not to one recruiter's chats. Its sourcing agent searches, assesses and drafts; a person approves everything that is sent.

| | |
| --- | --- |
| **Who uses it** | Sourcers and recruiters at agencies and in-house talent teams, their team leads, and whoever answers for consent and retention. |
| **Where it fits** | Ahanroba is the top of the funnel in the Resana Hire Stack. People who were found and warmed up in a pool are handed to a job in Kadr, which stays the hiring pipeline, with a partner token that can do nothing else. |
| **On its own** | Ahanroba runs with its own edition of Resana Core and its own sign-in. Without the stack, "Send to Kadr" creates a hand-over task for a person. |
| **Built with** | Python 3.14 and FastAPI, Next.js 16 and React 19, PostgreSQL with row-level security, OpenSearch and Qdrant for search, Kafka-compatible events, and Helm charts for Kubernetes. |

## What it does

Ahanroba turns years of resumes scattered across mailboxes, folders, spreadsheets and old ATS exports into a searchable, consented talent bank, and turns outreach into respectful, personalised conversations that belong to the organisation instead of to one recruiter's chats.

### AI on every page

Every page has an AI side to it. Home opens with an AI read of the talent bank and what needs attention first, a profile opens with an AI summary of the record (what the person does, how fresh the data is and how they may be contacted; it describes the record and never scores the person), and "Brief me on this page" opens a chat beside the work that answers from what is on the page. All of it runs on Ahanroba's own AI routes, and an answer written without a model says so.

### Activate the resume bank

Upload zip archives of PDFs, Word files and photos, spreadsheets and ATS exports. Declare the source, collection window and legal basis for each batch. AI maps spreadsheet columns (sensitive columns such as gender are never imported), documents are parsed, people are de-duplicated by exact identifiers, and every field keeps its provenance.

### Search the way you think

Write "senior Go developer, Tehran or remote, five years of experience", the same sentence in Persian, "golang senior remote" or Finglish. Ahanroba shows the filters it understood so you can fix them, searches your own bank and the consenting Resana network side by side, and explains why each person matched and how fresh the data is. Searches for protected attributes are refused.

### Pools, tags, tasks and a relationship timeline

Every person has a timeline, and saved searches alert you to new matches. Each pool is also a board of engagement stages (new, contacted, replied, interested, not now, not a fit, handed off) that moves on its own as messages are delivered, replies arrive and people are sent to Kadr, which stays the hiring pipeline. The Pools report turns those moves into an outreach funnel.

### Know how current the bank is

The Freshness report is a snapshot of the whole bank: how old the CVs are, when each person last had an interaction (a reply, a call, a meeting or a new application), how complete the profiles are, and how many people have been quiet for 180 days, by pool and by source. The quiet number opens the talent list filtered to exactly those people, ready to be put in a pool or a re-engagement campaign.

### Campaigns with opt-out built in

Multi-step email and SMS sequences inside the organisation's send window and caps. People who cannot be contacted, opted out, were messaged recently or work at off-limits companies are excluded automatically, with the reason shown. AI writes one personal sentence per person from facts in their record only; every message states where the data came from and links to a one-tap preference page.

### A reply inbox

It classifies replies (interested, not now, not interested, unsubscribe, automatic reply), stops the person's sequence, reminds you when "not now" is over, and honours opt-outs immediately.

### A sourcing agent

It takes a role brief, searches, assesses candidates against requirements with evidence, drafts messages and hands back a shortlist for approval. It never sends anything itself.

### Compliance by default

Provenance coverage, retention and re-permission campaigns, data requests, exports with watermarks, an audit log, and alerts on unusual viewing or export patterns.

### English and Persian, both complete

English is the default; each person can switch to right-to-left Persian with Jalali dates and Persian digits, the organisation chooses the language of shared text such as task titles and timelines, and every campaign or message is written in the candidate's language.

The application demo is recorded by the Playwright `demo` project against the real stack seeded with fictional people (`make seed-demo && make media`); none is drawn by hand.

## Architecture

A recruiter can search an imported résumé bank and save a pool without starting outreach. The API stores each organization’s records. Search maintains separate text and vector indexes. The agent can propose a shortlist and draft messages. Campaign approval and delivery use Core.

```mermaid
flowchart LR
    Web["Recruiter workspace"] --> API["Ahanroba API and MCP"]
    API --> PG[("PostgreSQL and transactional outbox")]
    API --> Queue["Kafka"]
    Queue --> Imports["Import worker"]
    Queue --> Agent["Sourcing missions"]
    Imports --> API
    Agent --> API
    API --> Search["Hybrid search"]
    Search --> Text[("OpenSearch")]
    Search --> Vectors[("Qdrant")]
    API --> Core["Resana Core"]
    Core --> Inbox["Replies and opt-outs"]
    Inbox --> API
    API -->|"Consented transfer"| Kadr["Kadr role"]
```

| Component | Stack | Responsibility |
|---|---|---|
| `ahanroba-web` | Next.js 16, React 19, next-intl, Tailwind 4 | English and right-to-left Persian UI, light and dark; BFF that keeps tokens server-side |
| `ahanroba-api` | FastAPI, SQLAlchemy, Postgres with RLS | Public `/v1` REST API, MCP server at `/mcp`, campaigns, inbox, compliance, outbox |
| `ahanroba-api` worker | same image, `worker` | Outbox relay, `core.*` event consumers, exports, notification delivery |
| `ahanroba-search` | FastAPI, OpenSearch, Qdrant, Valkey | Hybrid BM25 and vector search with rank fusion, query parsing and explanations |
| `ahanroba-import` | Python worker | Archive expansion, virus scan, parsing, column mapping, de-duplication, chunked commit |
| `ahanroba-agent` | Python worker | Sourcing missions with a budget, evidence-based assessment and drafted messages |
| Resana Core | Platform API v1 | Identity (OIDC), organisations, comms, approvals, AI gateway, network, DSR, billing |

Services never import each other; they talk over HTTP and CloudEvents on Kafka through a transactional outbox. Decisions behind the design are recorded in [`docs/adr/`](docs/adr/).

```mermaid
sequenceDiagram
    autonumber
    participant R as Recruiter
    participant W as ahanroba-web
    participant A as ahanroba-api
    participant C as Resana Core
    participant P as Person
    R->>W: Send campaign for approval
    W->>A: POST /v1/campaigns/{id}/launch
    A->>C: POST /platform/v1/approvals
    C-->>A: core.approval.decided (approved)
    A->>C: POST /platform/v1/sequences
    C->>P: Personalised email with provenance and opt-out link
    P->>C: Reply
    C-->>A: core.message.received
    A->>A: Classify, stop sequence, task, ahanroba.campaign.replied
```

## Quick start

Use a disposable development host with Docker Compose, GNU Make, Python 3.14 through uv, Node 24 and pnpm 12. Start from the repository root.

```bash
uv sync --all-packages --frozen --python 3.14
pnpm install --frozen-lockfile
make dev
```

On the first run, `make dev` creates `.env`, refreshes the free-model selection and starts Compose in the foreground. The model selection step queries the public catalogue. Keep `.env` and `.demo.json` private. You can browse the résumé bank and manage campaigns without a hosted AI key.

In a second terminal, wait for both services, then optionally load synthetic people and a draft campaign into a fresh project.

```bash
curl -fsS http://localhost:8090/readyz
curl -fsS http://localhost:8000/readyz
make seed-demo
```

Open **Campaigns → Draft** and inspect a saved step. Leave it in draft while checking the [import, search and handoff guide](docs/from-source.md).

| URL | What |
|---|---|
| http://localhost:3000 | Ahanroba (English; Persian under `/fa`) |
| http://localhost:8090/signup | Resana Core sign-up and sign-in |
| http://localhost:8000/docs · `/redoc` | API reference (Swagger UI and ReDoc, outside production) |
| http://localhost:8025 | Mailpit: every email the product sends |

`make seed-demo` writes the demo account to `.demo.json`. `make down` stops the stack.

Behind a TLS-intercepting proxy, point `CA_BUNDLE` at the proxy's CA file so image builds can reach PyPI and npm (Buildx bake reads files outside the repository only with `BUILDX_BAKE_ENTITLEMENTS_FS=0`, so copy the file into the repository or set that too); where Docker Hub is blocked, `MIRROR=mirror.gcr.io` pulls the base and infrastructure images through Google's mirror.

## Resana Hire Stack

Ahanroba also runs as one of six products on a shared platform — Keycloak SSO,
Resana Core, LiteLLM, Redpanda, Valkey, MinIO, Qdrant and PostgreSQL — described in
[`ecosystem/`](ecosystem/README.md) (identical in all six repositories). Ahanroba is a Tier B product: it keeps its own Core edition and sign-in, sends every model call through the stack's LiteLLM, and hands people from a pool straight into a Kadr job with a shared-Core partner token limited to `kadr.transfers:write` (`AHANROBA_KADR_API_URL`, `AHANROBA_ECOSYSTEM_*`, and `kadr_org_id` in the org settings). Without the stack, "Send to Kadr" creates a hand-over task as before.

On the stack Ahanroba also registers its tools on the shared Core's MCP gateway (`AHANROBA_ECOSYSTEM_MCP_URL`), so the browser companion and Resana Copilot can use them: on a LinkedIn or GitHub profile, the companion's panel adds the person to an Ahanroba pool. A gateway call carries the shared Core's agent token for a company. Ahanroba serves it in the workspace whose `kadr_org_id` names that company, as the member of that workspace with the caller's verified e-mail and with that member's own role, and refuses anyone else. On Kubernetes, the chart's `hireStack.coreInternalUrl`, `hireStack.coreNamespace` and `hireStack.offerTools` set this up, with `AHANROBA_ECOSYSTEM_CLIENT_SECRET` in the secret store.

```bash
cd ecosystem && cp .env.example .env && bin/resana-hire join ahanroba ..       # this checkout, on the running stack
```

On Kubernetes: `ecosystem/helm/resana-hire` for the platform, then `compose/products/ahanroba.join.yaml`. Standalone mode
(the quick start above) is unchanged. Decision: [ADR 0016](docs/adr/0016-resana-hire-stack.md).

### Resana Copilot

On the stack, Ahanroba's hand-overs to Kadr feed the copilot's automations (for example, a first read of every application Ahanroba sends). When `RESANA_COPILOT_URL` points to Core, use **Ask AI** for help on the current page or open the shared workspace to review candidate pools. The header link preserves the organization and language without putting an unsent draft in the URL. Opening it does not run an action. See [Resana Copilot](ecosystem/README.md#resana-copilot--one-ai-agent-across-the-products).

## Configuration

Every service reads its configuration from the environment; the complete, generated reference is [`docs/configuration.md`](docs/configuration.md) and CI fails when it drifts from the code. In development `make env` writes `.env` with random secrets. The settings people change most:

| Variable | Purpose |
|---|---|
| `AHANROBA_PUBLIC_URL` | Public origin of the web app, used in message links |
| `AHANROBA_SENDING_DOMAIN` | Sending identity for campaign mail |
| `AHANROBA_RATE_LIMITS` | Overrides for named rate limits, as JSON |
| `AHANROBA_SEARCH_PARSE_DEADLINE_S` · `AHANROBA_SEARCH_EXPLAIN_DEADLINE_S` | How long search waits for AI before falling back |
| `CORE_AI_PROVIDER` · `CORE_AI_MODEL_FAST` · `CORE_AI_FREE_MODELS_ONLY` | AI provider and models in Resana Core |
| `AHANROBA_DEV_SCHEDULER` | Run scheduled jobs inside the API worker instead of CronJobs |

## API, MCP and events

- **REST**: OpenAPI 3.1 in [`contracts/openapi/ahanroba-api.json`](contracts/openapi/ahanroba-api.json), attached to every release. Errors are RFC 9457 problems; unsafe calls take `Idempotency-Key`; edits need `If-Match`; `PATCH` is JSON Merge Patch ([ADR 0008](docs/adr/0008-api-contract-semantics.md)). Authentication is a Resana Core bearer token plus `X-Resana-Org`.
- **MCP** at `/mcp` uses the caller’s organization, scopes and role, including requests through the shared Core gateway. The [generated tool catalogue](docs/agent-actions.md) maps actions to their classes and documents intentionally unavailable actions. `python scripts/agent_actions.py` updates the catalogue and manifest. For instance, `start_campaign` requests approval before the first contact. See the [Core contract](docs/core-contract.md) for approval events.

- **Events**: CloudEvents 1.0 on Kafka with JSON Schemas in [`contracts/events/`](contracts/events/).

| Event | Topic | When |
|---|---|---|
| `ahanroba.talent.imported` | `ahanroba.talent` | An import batch is committed |
| `ahanroba.shortlist.ready` | `ahanroba.shortlist` | A mission's shortlist is ready or its budget ran out |
| `ahanroba.campaign.replied` | `ahanroba.campaign` | A person replied to a campaign, with the reply class |
| `ahanroba.pool.stage_changed` | `ahanroba.pool` | Someone moved to another engagement stage in a pool, by hand or automatically, with the reason |

- **Webhooks**: organisation admins register HTTPS endpoints in **Settings → Webhooks** and choose which of these events to receive. Each delivery is the CloudEvent as JSON, signed as in [Standard Webhooks](https://www.standardwebhooks.com/) (`webhook-id`, `webhook-timestamp`, `webhook-signature`, with both keys for 24 hours after a secret rotation), retried with back-off for about a day and kept in a delivery log that can resend. An endpoint that fails for three days or answers `410 Gone` is turned off and its admins are told. Endpoints must be public HTTPS addresses, checked again on every attempt.

How Ahanroba uses Resana Core, and which `core.*` events it consumes, is in [`docs/core-contract.md`](docs/core-contract.md).

## Tests

Nothing is mocked: tests run against real Postgres, Kafka, OpenSearch, Qdrant, Valkey, S3, SMTP, ClamAV, the self-hosted Resana Core and free AI models ([ADR 0007](docs/adr/0007-real-stack-tests-without-mocks.md)).

| Kind | Command | What |
|---|---|---|
| Unit | `make test` | Domain rules, normalisation, lexicon, metrics, event schemas, agent guards |
| End to end | `make e2e` | Every service as a real process; personas sign up, import, search, run campaigns, reply by email and exercise privacy flows |
| Contract | `make contract` | Schemathesis with all checks against the running API |
| Prompt evals | `make evals` | Golden sets for every prompt against real free models, scored after the deterministic guards with the product's thresholds, plus the raw model score ([ADR 0014](docs/adr/0014-rules-decide-what-models-only-suggest.md)) |
| Web unit | `make test-web` | Vitest for `lib/` and components |
| Browser | `make e2e-web` | Playwright journeys on desktop and a phone, with axe accessibility checks |
| Load | `make load` | k6 against a running stack with the SLO thresholds: reads, writes, own-bank and network search spread across 20 recruiter seats of the demo org; nightly on staging |
| Dependencies | `make audit` | Trivy over every shipped Python and Node dependency; in CI also on each image and nightly |

Coverage is measured across the unit tests and the service processes of the end-to-end run, and must stay at or above 85%.

CI reads the repository secret `OPENROUTER_API_KEY` for the end-to-end, browser, media and eval jobs; these share its free-model daily quota, so several full runs in one day can exhaust it. The nightly load test runs once a `staging` environment defines the variables `CORE_URL`, `API_URL` and `WEB_URL` and the secret `LOAD_ACCOUNTS`, the `.demo.json` that `make demo` writes for that stack.

## Deploy

Images are published to `ghcr.io/resana-ai/ahanroba/<component>` (signed with cosign, with SBOM and SLSA provenance) and the chart to `oci://ghcr.io/resana-ai/charts/ahanroba`.

```bash
helm upgrade --install ahanroba oci://ghcr.io/resana-ai/charts/ahanroba \
  --namespace ahanroba --create-namespace \
  --set host=ahanroba.resana.ai --set image.tag=<version>
```

The chart deploys the web app, API, workers and search with HPAs or KEDA, PodDisruptionBudgets, default-deny NetworkPolicies, a CloudNativePG cluster with backups and a pooler, External Secrets from Vault, a Gateway API `HTTPRoute`, migrations as a pre-upgrade Job, one CronJob per scheduled job, ServiceMonitors and PodMonitors, Sloth SLOs, alerts and a Grafana dashboard. It expects CloudNativePG, KEDA, External Secrets Operator, Envoy Gateway, Prometheus Operator and Sloth in the cluster, plus Kafka, OpenSearch, Qdrant, Valkey, S3 storage and Resana Core.

## Observability

| SLO | Objective |
|---|---|
| API and search availability | 99.9% |
| API reads · writes | p95 < 300 ms · p95 < 800 ms |
| Search over the bank and the network | p95 < 3 s |
| Campaign preview | p95 < 60 s |
| Import parse success | ≥ 97% |
| Public preference page availability | 99.95% |

Services export Prometheus metrics (`http_server_request_duration_seconds` and domain counters) and OpenTelemetry traces; logs are JSON with personal data scrubbed. Every alert links to its runbook in [`docs/runbooks/`](docs/runbooks/).

## Security and privacy

Tenant isolation with Postgres row-level security, encrypted contact values with keyed hashes for matching, contact reveals behind a scope and an audit trail, watermarked and expiring exports, a nonce-based Content-Security-Policy, server-held sessions, human approval for every first contact, and no use of protected attributes in search or ranking. The STRIDE threat model is in [`docs/threat-model.md`](docs/threat-model.md); report vulnerabilities privately as described in the [Resana security policy](https://github.com/resana-ai/.github/blob/main/SECURITY.md).

## Contributing

Conventional Commits, small pull requests, and `make lint typecheck test` before pushing (pre-commit runs Ruff, Prettier and gitleaks). Contract changes regenerate their artefacts with `make openapi`; configuration changes with `make config-docs`. Significant decisions get an ADR in [`docs/adr/`](docs/adr/).

## License

Proprietary. © 2026 Resana AI. See [LICENSE](LICENSE).
