# Search availability

**Alert:** `AhanrobaSearchAvailability` · **SLO:** 99.9% of `ahanroba-search` requests answer without a 5xx · **Severity:** page on fast burn

## What it means

The internal search service fails. The API turns its failures into `503` problems on `/v1/search`, so recruiters cannot search and the agent cannot run missions.

## Check

1. Readiness: `kubectl -n ahanroba exec deploy/ahanroba-search -- python -c "import urllib.request;print(urllib.request.urlopen('http://localhost:8001/readyz').read())"`. Only the index (OpenSearch and Qdrant) decides whether the pod gets traffic; `valkey` is reported beside it.
2. OpenSearch: cluster health of the `ahanroba-talent` index; red shards or a full disk make every query fail.
3. Qdrant: the `ahanroba_talent` collection exists and is green.
4. Logs: `kubectl -n ahanroba logs deploy/ahanroba-search --since=15m`. `embeddings_unavailable` means Core's `/ai/embeddings` is down; search then runs lexical only and should not fail.
5. Index stats (non-prod or through a port-forward with a service token): `GET /internal/v1/index/stats`.

## Mitigate

- OpenSearch red: restore from the daily snapshot or rebuild from Postgres. The index is derived data, so a rebuild is safe: `POST /internal/v1/index/rebuild` with a service token from `ahanroba-api` or `ahanroba-agent`, then watch `ahanroba_events_handled_total{group="ahanroba-search"}`.
- Valkey down: searches go on and the log says `valkey.away`. Each search process keeps its own results, so a further page can fail when another pod answers; the person searches again. Restart the Valkey pod if it is wedged.
- Scale: `kubectl -n ahanroba scale deploy/ahanroba-search --replicas=<n>`.
