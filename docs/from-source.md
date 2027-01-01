# Start a private sourcing workspace

Ahanroba includes a [development Core](../platform/core), a browser app and services for identity, search, résumé ingestion and sourcing missions. Use a disposable development host. The Compose stack uses ports also used by other Hire applications. Give each development stack its own host or configure a coherent set of origins and OIDC callbacks.

## Build from the checkout

Install Docker Compose, GNU Make, uv with Python 3.14 and Node 24 with pnpm 12. Use the repository root as your working directory.

```bash
uv sync --all-packages --frozen --python 3.14
pnpm install --frozen-lockfile
make dev
```

The [Makefile](../Makefile) generates a private `.env` when absent. The development helper reads the optional provider setting from its environment and refreshes model choices from the public catalogue. Keep provider credentials out of a demonstration using synthetic data. The [Compose file](../compose.yaml) starts the web, API, search and worker processes and their dependencies.

Wait for the two readiness checks in another terminal.

```bash
docker compose ps
curl -fsS http://localhost:8090/readyz
curl -fsS http://localhost:8000/readyz
```

For a new development project, run `make seed-demo` once. Keep the generated account file `.demo.json` private. Go to [the English workspace](http://localhost:3000) or [its Persian view](http://localhost:3000/fa). Core handles [sign-in](http://localhost:8090) and development mail arrives in [Mailpit](http://localhost:8025).

## Preview the standalone recruiter app

Use a free port for the web build when Compose already owns port 3000. Run these commands from the repository root after installing the workspace packages.

```bash
pnpm --dir apps/web run build --webpack
PORT=3107 pnpm --dir apps/web run preview
```

Open [sign-in](http://localhost:3107/login) and [documentation](http://localhost:3107/docs). Check [Persian sign-in](http://localhost:3107/fa/login) and [Persian documentation](http://localhost:3107/fa/docs) in a second browser profile. Follow a link into a feature guide and use Back to return. The preview serves the compiled web app. Signing in also needs the development services and a callback registered for the preview origin.

> [!TIP]
> The preview copies the public files and compiled assets into the standalone directory, then listens on `localhost`. Binding the standalone process directly to `127.0.0.1` can cause English pages to redirect repeatedly. Stop the process with Ctrl+C before rebuilding. The container keeps its own network settings.

## Try the recruiter workflow

1. Open the talent bank and find a synthetic person by name or skill. Check the original source and contact permissions before including a person in a pool.
2. Create a small pool. Open **Campaigns**, filter to drafts and search for the campaign name. Open a campaign to inspect its recipients and steps. A saved draft has no launch instruction.
3. In a workspace that also has Kadr installed, select an eligible person with consent for the transfer. Search private roles by title, verify the hiring team and review what will be sent. Stop before confirming if you only need a preview.
4. If the campaign list reaches a read limit, keep the existing selection and wait for the indicated retry time. A failed page can be retried without discarding the preceding page.

## Understand the data path

The [system diagram](../DEVELOPMENT.md#architecture) separates the source of record in PostgreSQL from the text and vector indexes. API and worker readiness are different checks. When an import finishes but new records cannot be found, compare the import result with the search and indexing worker state. A task can reach the approval queue without any message being sent. Check the approval and recipient eligibility before considering a retry.

Use the [Core contract](core-contract.md) for OIDC, organization roles and approval events. The [configuration reference](configuration.md) lists the service endpoints. The [agent action catalogue](agent-actions.md) lists the permissions for each tool. Shut down the development stack with `make down`.

