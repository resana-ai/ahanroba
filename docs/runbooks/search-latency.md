# Search latency

**Alert:** `AhanrobaSearchLatency` · **SLO:** 95% of `POST /v1/search` (own bank and network) under 3 s · **Severity:** ticket

## What it means

Searches are slow end to end. A search does: query parsing (AI, cached for 24 h in Valkey, deadline `AHANROBA_SEARCH_PARSE_DEADLINE_S`), BM25 in OpenSearch, vectors in Qdrant, reciprocal rank fusion, rerank, explanations for the top results (AI, deadline `AHANROBA_SEARCH_EXPLAIN_DEADLINE_S`), and the network search through Core.

## Check

1. Traces of slow searches: compare the spans for `/ai/chat/completions`, OpenSearch, Qdrant and `/platform/v1/network`.
2. AI: when the gateway is slow, the deadlines (4 s for parsing, 2 s for explanations by default) cap the wait and the response comes back with `degraded: true` or with field-based reasons. The late AI call keeps running in the background and fills the cache, so repeating the search gets the AI result. A rising share of degraded searches (`search_done` log lines with `degraded: true`) or of `ai_warm_failed` log lines means the gateway itself is struggling; see [ai-degraded](ai-degraded.md).
3. OpenSearch query latency and heap pressure; Qdrant search latency.
4. Candidate pool size: `AHANROBA_SEARCH_CANDIDATE_POOL` (default 300) and `AHANROBA_SEARCH_RERANK_TOP` (default 50) drive the work per query.

## Mitigate

- Lower `AHANROBA_SEARCH_PARSE_DEADLINE_S` and `AHANROBA_SEARCH_EXPLAIN_DEADLINE_S` so AI slowness degrades instead of blocking.
- Lower `AHANROBA_SEARCH_EXPLAIN_TOP` to explain fewer results synchronously.
- Scale `ahanroba-search` and the OpenSearch data nodes.
- If one tenant's bank is much larger than the rest, check that the tenant routing and filters are applied (a missing tenant filter would also be a security incident).
