# 0016 · Ahanroba joins the Resana Hire Stack (Tier B)

- **Status:** accepted
- **Date:** 2026-11-06

## Context

Six Resana hiring products were built to run alone, each with its own stand-in for Resana Core.
Their integration points (Kadr's hire event, Pazira's draft from a Kadr or Fori hire, Moaref's
referral status, Ahanroba's "send to Kadr", the product gateway) were written against the Platform
API contract but had never met each other, and several did not line up: the tenant travelled in
the CloudEvents `tenantid` extension while consumers read it from the payload, `source_ref` was an
object on one side and a string on the other, and the gateway existed on no Core.

## Decision

All six products keep their standalone mode unchanged and gain an ecosystem mode on one shared
platform, vendored identically into every repository as `ecosystem/`:

- **Identity:** Keycloak (realm `resana`, Organizations) is the identity provider; Resana Core
  (Kadr's `apps/platform`) brokers it and stays the OIDC issuer every Tier A product trusts, so
  product scopes, `resana_actor`, audiences and organizations keep their Core semantics.
- **Tier A** (Kadr, Pazira, Moaref, Fori) run on the shared Core: they register their manifest at
  startup, publish CloudEvents to the shared Redpanda and read each other only through Core's
  gateway with short-lived, audience- and scope-limited tokens.
- **Tier B** (Ahanroba, Niroo) keep their own Core edition and sign-in; they use the stack's
  LiteLLM, and cross-product calls use a shared-Core client whose scopes come from an allow-list.
- **AI** goes through Core's AI module and LiteLLM aliases; **semantic search** through Core's
  vector API on Qdrant (PostgreSQL and a hashing embedder as fallbacks).

Ahanroba is a Tier B product: it keeps its own Core edition and sign-in, sends every model call through the stack's LiteLLM, and hands people from a pool straight into a Kadr job with a shared-Core partner token limited to `kadr.transfers:write` (`AHANROBA_KADR_API_URL`, `AHANROBA_ECOSYSTEM_*`, and `kadr_org_id` in the org settings). Without the stack, "Send to Kadr" creates a hand-over task as before.

Ahanroba's tools are also on Core's MCP gateway. Ahanroba registers its manifest with its own
shared-Core client and accepts the gateway's agent tokens on `/mcp`: a token for a company is
served in the workspace linked to it (`kadr_org_id`), as the member with the token's verified
e-mail and that member's role in Ahanroba. A company with no linked workspace, a token without a
verified e-mail, or a caller who is not a member is refused.

## Consequences

- One sign-in, one AI gateway with budgets and PII masking, one event backbone and one vector
  store for every product; a model or provider change is one line of LiteLLM configuration.
- The bundle is copied, not referenced: `ecosystem/scripts/vendor.sh` keeps the six copies equal,
  and `ecosystem/VERSION` says which one a repository carries.
- `ecosystem/tests/e2e/journey.py` is the contract test of the whole: it walks one hire from SSO
  through a partner transfer, the hire event, the gateway hand-over and the AI copilot.
- Tier B products do not share Core's sign-in yet. Until their Core editions are federated with
  Keycloak, which is the next step, the gateway reaches Ahanroba by matching verified e-mails, so
  a person needs an account in both.
