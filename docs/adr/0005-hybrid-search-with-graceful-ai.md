# 5. Hybrid search with AI that may fail

- Status: Accepted
- Date: 2026-10-04

## Context

Recruiters write queries like «برنامه‌نویس ارشد Go، تهران یا دورکار، ۵ سال سابقه» or "golang senior remote". Keyword search misses synonyms and Finglish; vector search alone misses exact skills and filters. AI parsing makes structured filters from free text, but AI is slow, metered and sometimes unavailable.

## Decision

`ahanroba-search` combines BM25 in OpenSearch (with Persian normalisation and a shared lexicon of skills, roles and cities) and multilingual vectors in Qdrant, fuses them with reciprocal rank fusion, and reranks the top results. Query parsing and result explanations call the Core AI gateway with deadlines (`PARSE_DEADLINE_S`, `EXPLAIN_DEADLINE_S`) and a 24-hour Valkey cache. When the AI fails or times out, a rule-based parser over the same lexicon produces the filters and the response is marked `degraded`, which the UI states plainly; a call that only missed its deadline keeps running in the background and caches its result for the next search. Sensitive attributes (gender, age, marital status, religion, ethnicity, military service, photos) are refused in queries and never used as filters.

## Consequences

- Search keeps working at full speed when AI is down, with lower recall for unusual phrasing.
- The shared lexicon in `ahanroba_common.lexicon` is the single place for synonyms and labels, also used for localized filter chips and facets.
- Cached AI answers mean repeated queries are cheap and stable.
