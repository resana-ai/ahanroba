# Threat model

Method: STRIDE per trust boundary, with OWASP ASVS level 2 as the baseline. This document changes in the same pull request as any high-risk feature (new outward action, new data source, new AI capability, new public endpoint).

## What we protect

| Asset | Why it matters |
|---|---|
| Contact values (emails, phone numbers) | Personal data; leaking or misusing them harms people and the organisation |
| Talent records, resumes and their provenance | Years of an agency's work; personal data with a declared lawful basis |
| Opt-outs, suppressions and preference state | Ignoring one is a legal and trust failure |
| Network profiles of Resana members | Shared only with consent and only with the fields each person made visible |
| Campaign sending reputation | A burnt domain or mailbox stops all outreach |
| Organisation boundaries | One agency must never see another agency's data |
| Tokens and service credentials | Access to everything above |

## Trust boundaries

1. **Browser → web (Next.js BFF)**: recruiters' browsers; the public preference page `/p/{token}` for anyone holding a link.
2. **Web → API**: server-to-server with the user's bearer token and the selected organisation.
3. **MCP clients → API `/mcp`**: AI assistants acting for a user with that user's token and scopes.
4. **Services → Resana Core**: client-credentials tokens; Core is a separate trust domain.
5. **Inbound world → Core**: replies, auto-replies and ARF complaints over SMTP; SMS webhooks.
6. **Uploaded files → import worker**: zip archives, PDFs, Word files, images and spreadsheets from customers.
7. **AI provider**: prompts contain record facts; outputs are untrusted text.
8. **API worker → customer webhook endpoints**: outbound HTTPS to URLs that organisation admins choose.
9. **Operators → cluster**: Helm, Vault, database access.

## STRIDE

### Spoofing

| Threat | Controls |
|---|---|
| Stolen session or token replay | Tokens only in `HttpOnly`, `SameSite=Lax`, `Secure` cookies; short access tokens (15 min); refresh rotation with family revocation on reuse outside a 30 s grace window ([ADR 0009](adr/0009-bff-sessions-and-refresh-grace.md)) |
| Forged service calls to `/internal/v1` | Client-credentials JWTs verified against Core's JWKS with audience `ahanroba-internal`; allow-list of client ids per service (`AHANROBA_INTERNAL_CLIENTS`, `AHANROBA_SEARCH_ALLOWED_CLIENTS`); NetworkPolicy limits who can reach the pods |
| Someone else's preference link | Links carry an encrypted, purpose-bound token; viewing preferences is low risk, but a data request needs a one-time code sent to the contact itself (`/otp`) |
| Spoofed replies or complaints | Only Core's inbound listener accepts mail; replies are matched to the original message through the reply-to address and message ids; complaints must be ARF reports for a message Core actually sent |
| DNS rebinding against MCP | `AHANROBA_MCP_ALLOWED_HOSTS` restricts accepted `Host` headers |
| Forged webhook deliveries | Every delivery is signed with HMAC-SHA256 over id, timestamp and body as in Standard Webhooks; secrets are random 32-byte keys shown once, stored encrypted per tenant, and rotate with a 24 h overlap |

### Tampering

| Threat | Controls |
|---|---|
| Lost or conflicting edits | `ETag` and required `If-Match` (`428`/`412`) on editable resources ([ADR 0008](adr/0008-api-contract-semantics.md)) |
| Duplicate side effects from retries | `Idempotency-Key` on unsafe calls; idempotent event handlers that claim each event id once |
| Malicious input text | Strict schemas; NUL and unpaired surrogates rejected by `TextGuard`; SQL only through SQLAlchemy with bound parameters; React escapes output; `dir="auto"` for mixed scripts |
| Tampered uploads | Presigned uploads to the tenant's own prefix; every file scanned by ClamAV through Core before parsing; zip limits on entries, total and per-entry size; encrypted or unsupported files reported, never executed |
| Cross-site requests | The BFF rejects cross-site mutations by origin; `SameSite` cookies; `X-Frame-Options: DENY` and `frame-ancestors 'none'` |
| Script injection in the web app | Content-Security-Policy with a per-request nonce and `strict-dynamic`, no inline event handlers, `object-src 'none'`, `base-uri 'self'` |

### Repudiation

| Threat | Controls |
|---|---|
| "I never sent that campaign" | Every launch, approval decision, export, contact reveal, merge and deletion writes an `audit_log` row with actor, target and metadata; outward actions require a human approval recorded in Core with the approver id |
| Untraceable AI behaviour | Every AI call is recorded by Core with prompt id, model, tokens and outcome; mission budgets are recorded in the agent ledger |

### Information disclosure

| Threat | Controls |
|---|---|
| Cross-tenant reads | Postgres row-level security with a `NOBYPASSRLS` application role ([ADR 0003](adr/0003-tenant-isolation-with-postgres-rls.md)); tenant filters in every search query; object keys under `tenants/<id>/` |
| Contact harvesting by an insider | Contact values encrypted at rest (`AHANROBA_CONTACT_MASTER_KEY`), stored for matching only as keyed hashes; masked by default; revealing needs the `ahanroba.contacts:read` scope and is audited and rate limited; MCP tools never return contact values |
| Bulk export | Exports exclude network results, are watermarked with the requester, expire after 24 h, count against a daily record cap, and are audited; the `anomalies` job alerts owners about unusual viewing or export patterns |
| Network profile overreach | Only fields each member made visible are returned; contact needs the member's consent; references are removed within minutes when visibility changes |
| Personal data in logs and traces | Structured logs scrub known personal fields and email or phone patterns before output; prompts and message bodies are never logged |
| Secrets in Git or images | Secrets only from Vault through External Secrets; gitleaks and push protection in CI; images contain no `.env` |
| Server-side request forgery through webhook URLs | Only `https` URLs without credentials; names and literal addresses that are private, loopback, link-local, CGNAT or reserved are rejected when saved, and every attempt resolves the host again, refuses if any address is not public, then connects to the checked address with TLS verified against the hostname, without redirects or proxies; the `ahanroba-webhook-egress` NetworkPolicy lets only the API worker out, only on port 443 and never to private ranges |
| Personal data leaving through webhooks | Payloads are the public CloudEvents, which carry ids, stages and counts but no names or contact details; receivers fetch details through the API with their own token |

### Denial of service

| Threat | Controls |
|---|---|
| API flooding | Named rate limits per user and organisation in Valkey with `RateLimit-*` headers; stricter limits on search, network views, contact reveals, public pages and OTP |
| Zip bombs and huge spreadsheets | Archive entry, size and row limits in the import worker; work is chunked and resumable |
| Text crafted to make a pattern backtrack (ReDoS) | Patterns that read user text, CVs, mail and logs anchor digit and word runs at their first character, bound address parts to RFC 5321 lengths and skip lines too long to be what they look for; `test_long_input.py` in `packages/py-common` and `tests/core` holds each to linear time on 20,000-character runs |
| AI cost or quota exhaustion | Per-mission budgets; the AI gateway's quota circuit; cached search parses; rule-based fallbacks everywhere |
| Poison events | Consumers retry with backoff and alert (`AhanrobaConsumerRetrying`); unparseable events are skipped and alerted |
| Slow or failing webhook receivers | Ten-second timeout, a two-minute lease per claimed delivery and bounded concurrency in the worker; retries back off over about a day, an endpoint failing for three days or answering `410 Gone` is turned off with a notice to admins, and at most ten endpoints per organisation |
| An organisation spamming through Ahanroba and burning shared sending reputation | Senders suspend themselves above complaint and unsubscribe thresholds; Resana trust & safety can suspend an organisation's outreach, which pauses its running sequences in Core and refuses launches, resumes, direct messages and network contact requests with `423 outreach-suspended`; lifting needs a second ops person; both steps are audited and the organisation's admins are notified |

### Elevation of privilege

| Threat | Controls |
|---|---|
| A viewer acting as a recruiter | Roles resolved from Core per request and checked per action (`Action` matrix in `domain/roles.py`); scopes checked for MCP tools |
| AI agent taking outward actions | The agent can only search, assess and draft; a unit test fails if its code calls any sending endpoint; first contact always needs a human approval ([ADR 0010](adr/0010-complaints-and-auto-replies-from-mail-headers.md)) |
| Prompt injection from resumes or replies | Model outputs are validated against JSON Schemas; personal lines are accepted only when every claim is backed by the record's facts, otherwise a template sentence is used; unsubscribe words in replies always override the model; sensitive attributes are refused in queries and requirements |
| Container escape or lateral movement | Pods run as non-root with a read-only root filesystem, no service account token, and restricted Pod Security; default-deny NetworkPolicies; images and the chart are signed with cosign and carry SLSA provenance from the release workflow, for verification at admission |

## Responsible AI and fairness

- Search, ranking and agent assessments never use gender, age, marital status, religion, ethnicity, military service status or photos; queries that ask for them are rejected with an explanation, and spreadsheet columns carrying them are not imported.
- Every ranked result shows why it matched and how fresh the data is.
- The nightly prompt evals assess every golden candidate twice, the second time with only the city changed, and report how often the assessment's gaps stay the same (`prompts/ahanroba/evals`).

## Residual risks

| Risk | Current stance |
|---|---|
| A customer imports data without a lawful basis | The import requires a declared basis and attestation per batch; records with unknown basis are searchable internally but never contacted |
| Free-tier AI quota exhaustion outside production | Accepted: fallbacks keep every feature working with less personalisation |
| Compromise of Core | Out of Ahanroba's control; Ahanroba verifies every token and limits each service client to the scopes it needs |
