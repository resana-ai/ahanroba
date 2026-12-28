# Ahanroba integration checks

Run these checks in a disposable OpenSandbox with Python 3.14 and PostgreSQL 17. Never point the fixtures at live accounts or a production database. The API tests use `uv sync --all-packages --frozen` followed by `uv run --no-sync pytest -q -m "not integration and not e2e and not eval and not ai"`. The original run passed 520 tests and deselected 62 with a sandbox-only NumPy 2.3.5 override. No real model invocation was required for these checks.

On Linux x86-64 with CPython 3.14 the lockfile now selects NumPy 2.3.5. Search startup otherwise failed in Qdrant's NumPy import on a CPU without x86-64-v2, with both 2.4 and 2.5 wheels. Verify the locked dependency by running `uv sync --locked --no-dev --package ahanroba-search --no-editable` and then `.venv/bin/python -c "import ahanroba_search.main, ahanroba_search.worker"`. Use a development environment to run `pytest -q apps/search/tests`. All 14 search tests passed in OpenSandbox with the revised lock. The locked API, agent, import and primary Core entry points also imported successfully.

## Core setup

Install a fresh Core v2 checkout. For the registry checks use commit `ae2e390` with `CORE_PRODUCT_MANIFESTS` pointing to its `deploy/products` directory. Set `CORE_ENV=test`, a new random `CORE_SECRET_KEY` of at least 32 characters, a database URL for a disposable PostgreSQL database, `CORE_PUBLIC_URL=http://localhost:8869` and matching random service credentials in both processes. Keep the same Core key for the lifetime of a database. In the Core checkout run `uv sync --frozen --no-dev`, `uv run resana-core migrate` and `uv run resana-core serve --port 8869`. Verify discovery and JWKS respond before proceeding.

## Partner membership

1. Set the shared Core service credential in `CORE_CLIENT_SECRET_AHANROBA_API` and give Ahanroba's test settings the matching `ecosystem_client_secret`, issuer, and `ecosystem_token_url` ending in `/oauth/token`. Supply fresh values for the primary API, storage and contact secrets.
2. In the disposable Core database create a synthetic user with a verified email under `.invalid`, a new organisation, its owner membership and an Ahanroba installation. The fixture used the `platform.users`, `platform.orgs`, `platform.memberships` and `platform.org_products` tables. No existing rows were reused.
3. Call `await ahanroba_api.services.gateway._core_member(settings, user_id, org_id)`. Assert that both `email_verified` and the original email are returned. This invokes the product's service credentials flow and Core's `GET /platform/v1/users/{id}`.
4. Repeat with a different organisation ID. Expect `Problem.status == 403`. Remove the Ahanroba installation for the synthetic organisation only, repeat with its original ID, and expect 403 again. All three checks passed against Core over HTTP.
5. To exercise the real Kadr service client, install Kadr and Ahanroba in a disposable Core organisation and publish one Kadr job. Point `KADR_TEST_JOB` to a temporary JSON file with `org_id` and `job_id`, set `CORE_CLIENT_SECRET_AHANROBA_API` for the test service, then run `.venv/bin/python scripts/verify_kadr_transfer.py`. Use Core on localhost port 8899 and Kadr on port 8801. The test acquires the partner grant, lists open jobs and submits a synthetic contact with consent. Kadr created a candidate and application, then returned the same two IDs and `duplicate=true` on replay. This checks the real service client. Selecting a person's contact in the UI still needs a separate connected check. The upstream contact mapper now rejects invalid names and cities longer than Kadr allows before it requests a contact.

The public English entry is `/login`, Persian is `/fa/login` and the English guide is `/docs`. SMS/email, object storage, Kafka, search infrastructure and agent execution still require their own connected runs.

## Daily action lists

The recruiter dashboard now groups the signed-in user's overdue tasks and tasks due today. Separate lists show profiles with a blocked channel or a channel restricted to permission renewal. Select a task to open its talent record or the tasks page. A permission row opens the record for inspection. Selecting it never sends a message or changes permission. The live queries use the active organisation and user in the cache key and refresh every two minutes.

Use the category controls to switch lists and page through four rows at a time. Export counts produces a CSV with category, loaded count and coverage. It contains no names, titles, dates, contact data, URLs, record IDs or amounts. The data comes from up to 100 records per source query. The interface marks an incomplete page and distinguishes inaccessible lists from zero results. For the focused component tests run `pnpm exec vitest run --maxWorkers=1 src/components/daily-actions.test.tsx` from `apps/web` in OpenSandbox. The tests exercise the component with synthetic inputs and do not require live accounts.

## Browser checks

Use Node 24 and the repository's pinned pnpm in an isolated sandbox. From the product root run `pnpm install --frozen-lockfile --filter web...`, then run `pnpm exec tsc --noEmit` in `apps/web`. Start the app there using `pnpm exec next dev -H localhost -p 3660`. In Moaref and Pazira, run `node scripts/brand-assets.mjs` in the same directory before starting Next.

Use Chromium with a clean browser context and a light OS preference. Open both languages at desktop width and Persian at 390 × 844. Check that the document fits the viewport and starts dark. Hover and click the third illustrated object, move away, press Escape, then Space. Inspect the selected stage and its pressed state. Verify that the illustration has no motion button and that reduced motion disables the loop. Open the Sourcing menu. Check that the grouped chapters have a search field. Confirm the handbook, AI workflows, integrations and API links have localized destinations, for example `/reference/index.html?lang=fa&section=api`. Close with Escape and visit the guide. The same reference link should appear in the integrations group. Press `/`, search for a section title, try an unmatched query, clear with Escape, select the second illustrated step and expand troubleshooting. Finally choose light mode and navigate again to verify the choice persists.

The [screenshots](media/hire/) are real Next.js pages captured by Playwright in OpenSandbox on 20 December 2026. The browser checks used the Python Playwright driver. The repository includes a matching TypeScript regression test in `apps/web/e2e/workflow.spec.ts`.

The full standalone Next.js production build and separate `tsc --noEmit` run passed on Node 24 in a 1,450 MiB sandbox. The sandbox configuration set Next’s experimental CPU count to one and skipped the duplicate in-build type check. Serve the standalone app on port 3000 with `HOSTNAME=0.0.0.0` and the public origin set to `http://localhost:3000`. Use the same `public` and `.next/static` directories as the built app. In Chromium test both 1440 × 1000 and 390 × 844. Verify Estedad loads for Persian and that the workspace fits without sideways page scrolling.

For the authenticated workspace, migrate Ahanroba's own Core with `deploy/core/clients.yaml`, set `AHANROBA_WEB_URL=http://localhost:3000` and use fresh per-client secrets. Serve that Core on port 8090. Migrate the product database with the `ahanroba_app` role present and run the API under that restricted role with Redis. Use the signup and PKCE steps in `apps/web/e2e/helpers.ts`. The signed-in browser posted two team pools to the product's authenticated `/api/v1/pools` route. Both returned 201. The stage selector and pool drill-down worked after reload. The browser collapsed the sidebar, reopened it and verified the mobile page width was 390 pixels. See [desktop](media/hire/ahanroba-workspace.png) and [mobile](media/hire/ahanroba-workspace-mobile.png) captures.

The sandbox ran the dashboard without a model provider and with the object store disconnected. The AI insight identifies its rules-based summary when generation is unavailable. The partner tests above ran separately against the shared Core v2 issuer.

In a clean dark context, inspect the CSS variables on the root element. Both the public site and the signed-in dashboard should use `#090909` for the canvas, `#121212` and `#1b1b1b` for surfaces, `#2b2b2b` for borders, `#f6f6f6` for text and actions, and `#ababab` for muted text. In the dashboard check that the header has no background image or border, the metric group has a one-pixel rule, and its cells have no corner rounding.

On a 1440-pixel screen the dashboard illustration measured 346 × 274 pixels. Focus a workflow stage, pin it with Space and release with Escape. Verify that there is no play or pause button. Open the [expanded viewer](media/hire/ahanroba-explore.png), hover over a labeled step and pin it. Inspect the explanation below the illustration and close with Escape. At 390 pixels, reopen it and verify the content fits the dialog width. Close it with the close button.

## Optional shared Core prompt registry

Ahanroba's own Core image reads its eleven `prompts/ahanroba/*.yaml` definitions directly. To also publish them in the shared Core v2 registry, first sync `deploy/resana/product.yaml` so `ahanroba-api` can request `core.ai:write`. From a checkout with dependencies installed, inspect the converted definitions via `uv run --no-sync python scripts/register_core_prompts.py --export`. The script keeps product variables under `input` for Core v2 and preserves the built-in locale and date variables.

For publication set `CORE_INTERNAL_URL` to the trusted shared Core origin and inject `CORE_CLIENT_SECRET_AHANROBA_API` from the runtime secret store. Run the same command without `--export`. It obtains a service token and writes the prompts under `prompts/ahanroba/`. In OpenSandbox, two passes yielded 22 HTTP 200 responses. Rendering the reply classifier through Core v2 included its synthetic input. This sync does not switch the primary identity or invoke a model.

## Deployment configuration

Set the required variables for a disposable environment and run `docker-compose -f compose.production.yaml config --quiet`. The OpenSandbox run used Compose 2.26.1 and temporary variable values. It validated service configuration and dependencies. No Docker daemon, running production image or live Coolify service was tested here. See [the deployment guide](production-compose.md).

## Core playbook handoffs

Production Compose points `RESANA_WORKFLOWS_URL` at `CORE_PUBLIC_URL` followed by `/copilot`. Set an HTTPS endpoint explicitly to override it. HTTP loopback addresses are accepted for isolated testing. Set the variable to an empty value in a standalone process with no Copilot service. The optional inline chat setting `RESANA_COPILOT_URL` is a fallback when the workflow variable is absent. Each handoff requires a valid Core organisation. Product sign-in alone grants no Core permissions.

A recruiter with access to talent records sees the sourcing shortcuts only once an administrator has linked the workspace via `kadr_org_id`. The browser checks that `/v1/me` belongs to the current local workspace and reads the separate `shared_org_id` in its response. An absent mapping leaves the shortcuts hidden. Opening `ahanroba_pools` asks Core to prepare a pool review. Opening `channel_review` prepares Kadr jobs, Moaref openings and Ahanroba pools in that order. Enter the role in Core.

Each link opens a review in a new tab without a referrer. Confirm the organisation, language and named playbook. Check that no agent run starts until the operator explicitly requests it in Core. Never put a candidate identifier, private message or contact detail into a URL. The standard links carry only the organisation, locale and playbook. Optional fragments can still appear in browser history.

Inside OpenSandbox, run the following from `apps/web` with workspace dependencies installed.

```bash
node node_modules/vitest/vitest.mjs run --maxWorkers=1 copilot command-palette src/components/daily-actions.test.tsx
node node_modules/typescript/bin/tsc --noEmit
```

From the repository root, `.venv/bin/python -m pytest -q apps/api/tests/unit/test_workspace_link.py apps/api/tests/unit/test_gateway.py` checks the link and access controls. Repeat with an unlinked workspace and a read-only member to verify that no review links appear.

### Contextual Copilot in Pools

Configure `RESANA_WORKFLOWS_URL` with the Core HTTPS address ending in `/copilot` or use a local Core address in OpenSandbox. `RESANA_COPILOT_URL` is the fallback. Sign in as a recruiter whose active Ahanroba workspace has a shared Core organisation. Open Pools in each language and inspect the first header action. The English label is “Copilot · Plan outreach”. Its destination should contain only the Core organisation, current language, `playbook=ahanroba_pools` and `guidance=actions`. The link should use the shared Core organisation, never the local organisation ID. Changing list filters must leave the destination unchanged. Opening the link must not execute a playbook. Sign out or remove both environment settings and check that the Core action is absent when unavailable.

In OpenSandbox, run the web project’s `vitest run src/components/copilot-workflows.test.tsx` and `playwright test e2e/workflow.spec.ts` against the local web server. Use synthetic organisations only. Earlier dashboard captures may still show the retired motion control.

### Release checks for agents

In a disposable OpenSandbox, validate `compose.production.yaml` with Docker Compose using temporary values and keep its expanded output private. Run the migration service against a fresh PostgreSQL database. Use separate migration and runtime roles. The API role should have no superuser or row security bypass privileges. Grant usage on the application schema, the required data access on application tables and usage on sequences. Set default privileges as the migration owner for future tables and sequences. Keep the version table under migration control.

Use a separate runtime login for the agent. The agent migration creates its schema as the migration owner. A distinct runtime role needs grants there, even when the API login already has privileges in `public`. The following example uses the role name from the isolated grant check. Replace it with the role behind `AHANROBA_AGENT_DATABASE_URL`. Run as the migration owner in the agent database.

```sql
GRANT USAGE ON SCHEMA ahanroba_agent TO ocr_agent_runtime;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA ahanroba_agent TO ocr_agent_runtime;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA ahanroba_agent TO ocr_agent_runtime;
ALTER DEFAULT PRIVILEGES IN SCHEMA ahanroba_agent
  GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO ocr_agent_runtime;
ALTER DEFAULT PRIVILEGES IN SCHEMA ahanroba_agent
  GRANT USAGE, SELECT ON SEQUENCES TO ocr_agent_runtime;
```

For the API simulation use `pytest -q apps/api/tests/unit/test_mcp_path.py apps/api/tests/unit/test_mcp_catalog.py`. Supply the product's own Core secret independently. Set the shared token endpoint and client secret together for partner transfers or shared MCP. The production Compose file derives these from `CORE_INTERNAL_URL` and `CORE_CLIENT_SECRET_AHANROBA_API`. The public issuer must match the shared Core token issuer.

A Compose installation without CronJobs can opt into the worker scheduler with `AHANROBA_WORKER_SCHEDULER=true`. Use a single scheduler. Review all jobs, including retention, purge, campaign checks and reminders, before enabling it. This option defaults to off. The sandbox loaded the setting and did not execute those jobs.
