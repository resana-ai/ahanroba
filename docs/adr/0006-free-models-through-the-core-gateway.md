# 6. Free OpenRouter models through the Core AI gateway outside production

- Status: Accepted
- Date: 2026-10-05

## Context

Prompt evals, the e2e suite and local development all need a real model; mocking model output would hide the failures that matter (invalid JSON, wrong fields, hallucinated facts). Paid usage from every developer machine and CI run is not acceptable outside production.

## Decision

All AI calls go through Core's gateway (`/platform/v1/ai/chat/completions`), which owns prompts, schemas, validation, retries and cost accounting. Outside production the gateway uses an OpenAI-compatible provider pointed at OpenRouter with free models only: `CORE_AI_FREE_MODELS_ONLY=true` refuses any model id without the `:free` suffix at startup and on every call. A fallback list of free models is sent with each request. When the provider reports an exhausted daily quota (HTTP 429 with `X-RateLimit-Remaining: 0` and a reset more than a minute away), the gateway opens a circuit until the reset instead of retrying, so callers fall back immediately.

## Consequences

- Evals and e2e tests exercise real model behaviour at no cost; they are limited by the free tier's daily request quota, so heavy fuzzing relies on the search AI cache.
- Every feature has a tested rule-based fallback, because the free tier does run out.
- Production swaps the provider and model ids through configuration only.
