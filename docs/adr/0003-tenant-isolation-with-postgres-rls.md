# 3. Tenant isolation with Postgres row-level security

- Status: Accepted
- Date: 2026-10-02

## Context

Every record in Ahanroba belongs to one organisation, and a leak between organisations (one agency seeing another agency's candidates) would end the product. Filtering by `tenant_id` in every query works until one query forgets it.

## Decision

Every tenant table has a `tenant_id` column and a row-level security policy that compares it with `current_setting('app.tenant_id')`. The application connects as `ahanroba_app`, a role with `NOBYPASSRLS`; migrations run as the owner role `ahanroba`. Each request and each job opens its session with the tenant set (`tenant_session`, which runs `set_config('app.tenant_id', …, true)` for the transaction). The only cross-tenant read is the enumeration of tenant ids by scheduled jobs, which opens a session with `app.rls_bypass` and then does all real work one tenant at a time. Search and object storage keep the same boundary: OpenSearch and Qdrant queries always carry the tenant filter, and object keys start with `tenants/<id>/`.

## Consequences

- A query that forgets its tenant filter returns nothing instead of another tenant's rows.
- Two database roles and two URLs exist (`AHANROBA_DATABASE_URL` for the app, `AHANROBA_OWNER_DATABASE_URL` for migrations).
- Background jobs must enumerate tenants; `for_each_tenant` isolates failures per tenant.
