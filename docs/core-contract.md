# Resana Core contract

Ahanroba depends on Resana Core only through the contract below: OIDC, the Platform API v1 and `core.*` CloudEvents. Development, CI and the e2e suite run against the self-hosted edition in `platform/core` ([ADR 0002](adr/0002-self-hosted-core-edition.md)); production points the same settings at the managed Core. The client lives in `packages/py-common/src/ahanroba_common/platform.py`.

## Identity

| Item | Value |
|---|---|
| Discovery | `GET /.well-known/openid-configuration` |
| Endpoints | `/oauth/authorize`, `/oauth/token`, `/oauth/jwks`, `/oauth/userinfo`, `/oauth/revoke`, `/oauth/logout` |
| Web client | `ahanroba-web`, public, authorization code with PKCE (S256) and rotating refresh tokens; audience `ahanroba` and `resana-platform` |
| Service clients | `ahanroba-api`, `ahanroba-search`, `ahanroba-import`, `ahanroba-agent`; confidential, client credentials; scopes `platform` and `ahanroba.internal`; audience `resana-platform` and `ahanroba-internal` |
| User token claims | `sub`, `aud`, `scope` (product scopes such as `ahanroba.campaigns:write`), `exp` |
| Refresh rotation | A rotated refresh token is accepted for `CORE_REFRESH_REUSE_GRACE_S` (30 s) when it has a successor; any other reuse revokes the family ([ADR 0009](adr/0009-bff-sessions-and-refresh-grace.md)) |

Clients are declared in `deploy/core/clients.yaml` and synced by `resana_core migrate`. Org membership and role are not in the token: the API resolves them with `POST /authz/check` and caches the answer for `AHANROBA_AUTHZ_CACHE_S`.

## Platform API v1

Base URL `CORE_PUBLIC_URL/platform/v1`, bearer service token. Tenant-scoped calls carry `X-Resana-Org: <org id>`; calls that create something carry `Idempotency-Key`. A `5xx`, timeout or connection error raises `CoreUnavailable` and the caller degrades or retries; a `4xx` raises `CoreError` with the problem body.

| Capability | Call | Used by | Purpose |
|---|---|---|---|
| Authorization | `POST /authz/check` | api | Org membership and role of the caller |
| Organisations | `GET /orgs/{id}`, `GET /orgs/{id}/members` | api, agent | Org name, members and admins for approvals and assignment |
| Entitlements | `GET /entitlements` | api | Plan quotas (`ahanroba:records`, `ahanroba:active_campaigns`, …) |
| Metering | `POST /usage` | api | Network views, SMS segments, missions and AI tokens, with an idempotency key |
| Messages | `POST /messages`, `GET /messages/{id}` | api | One-off messages and contact requests; reading inbound reply text |
| Sequences | `POST /sequences`, `PATCH /sequences/{id}`, `POST /sequences/{id}/enrollments/{id}/stop`, `…/resume` | api | Campaign delivery within send windows and caps; stop on reply, resume after an out-of-office return date |
| Suppression | `POST /suppressions` | api | Opt-outs by contact hash per org and channel |
| Mailboxes | `GET /connections?kind=mailbox` | api | Recruiters' connected mailboxes as senders |
| Notifications | `POST /notifications` | api worker | Email (and push where available) for notifications the user enabled, with title and body already rendered in the recipient's language |
| OTP | `POST /otp`, `POST /otp/{id}/verify` | api | Verifying the owner of a preference link before a data request; `locale` is the preference page's language |
| DSR | `POST /dsr/{id}/result` | api | Reporting the export or deletion of a person's data |
| Approvals | `POST /approvals`, `GET /approvals`, `POST /approvals/{id}/decision` | api, agent | Human approval of outward actions (campaign launch, mission plan) |
| Files | `POST /files/scan` | import | Antivirus scan before parsing |
| Documents | `POST /documents/parse` | import | Structured facts from resumes |
| Matching | `POST /match/score` | agent | Evidence-based score of a candidate against requirements |
| Network | `GET /search/talent`, `GET /profiles/{id}` | search, api | Discoverable profiles, only with the fields each person made visible |
| Agents | `POST /agents/runs`, `POST /agents/ledger` | agent | Registering a mission run and its budget ledger |
| AI | `POST /ai/chat/completions`, `/ai/embeddings`, `/ai/rerank` | api, search, import, agent | Prompt-by-id completions validated against the prompt's JSON Schema; local embeddings and reranking |

The client also implements `POST /audit` and `POST /skills/normalize`, which Ahanroba does not call today: audit records are kept in Ahanroba's own `audit_log`, and skills are normalised with the shared lexicon.

### AI gateway

- Requests name a prompt (`prompts/ahanroba/<name>`) and pass variables; Core renders the template with `today`, `today_jalali` and `locale` added, calls the provider, validates the JSON against the prompt schema and retries once with the validation errors. `locale` is `en` unless the caller sends `fa`.
- `503 ai-unavailable` means no answer is coming: provider down, quota exhausted (Core keeps a circuit open until the provider's reset time), or a non-free model refused by `CORE_AI_FREE_MODELS_ONLY`. Every caller has a rule-based fallback ([ADR 0005](adr/0005-hybrid-search-with-graceful-ai.md), [ADR 0006](adr/0006-free-models-through-the-core-gateway.md)).

## Events consumed

Core publishes CloudEvents 1.0 through its own outbox. `ahanroba-api-worker` consumes them in group `ahanroba-api`; handlers are idempotent (each event id is claimed once per consumer).

| Type | Topic | Ahanroba reaction |
|---|---|---|
| `core.message.received` | `core.message` | Classify the reply (or take `kind: auto_reply` from mail headers), update the enrollment, timeline, inbox, tasks and notifications |
| `core.message.delivered` · `core.message.failed` | `core.message` | Delivery stats, bounces, contactability |
| `core.message.complained` | `core.message` | Mark the message complained; counts toward the sender's complaint rate |
| `core.contact.unsubscribed` | `core.contact` | Opt the matching records out of that channel and stop their sequences |
| `core.approval.decided` | `core.approval` | Start or reject a campaign launch or a mission plan |
| `core.profile.visibility_changed` · `core.profile.deleted` | `core.profile` | Remove network references from pools and shortlists within 5 minutes |
| `core.consent.granted` · `core.consent.revoked` | `core.consent` | Open or close a network contact request |
| `core.dsr.requested` | `core.dsr` | Export or delete the person's data and report the result |
| `core.org.membership_changed` · `core.user.deleted` | `core.user` | Reassign ownership and invalidate cached roles |
| `core.entitlement.changed` | `core.entitlement` | Refresh cached plan limits |

## Events Ahanroba publishes

Public events and their JSON Schemas are in [`contracts/events/`](../contracts/events/): `ahanroba.talent.imported`, `ahanroba.shortlist.ready` and `ahanroba.campaign.replied`. Internal `ahanroba-int.*` topics are not part of the contract.

## Reconcile a sourcing charge

Open the organization's Billing page in Core and select Agent operations. Match the operation to its mission, approval, receipt, original amount, refund and remaining mission budget. Every amount on the receipt is in IRR. The balance records that mission's spending allowance at settlement time.

Set `budget.max_ai_cost` in integer rials when starting the mission. Its default is 2,000,000 IRR. A positive dollar-only result pauses processing until a rial price is available. Free responses may report zero. The planner runs before brief approval. Later charges carry the brief's approval reference, including on retry.

The agent sends unsynced records to `POST /platform/v1/agents/ledger` in ascending order, in pages of 500. Each acknowledged page commits separately. Retry sync with the original records and receipt IDs. Investigate a 409 against the original charge before changing any amounts. For 422 verify the exact tenant, mission, brief, approval status and currency. A final shortlist summary never bills its component operations a second time.
