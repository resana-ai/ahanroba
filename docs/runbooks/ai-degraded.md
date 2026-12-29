# AI degraded

**Alert:** `AhanrobaAiDegraded` · **Severity:** ticket

## What it means

More than half of the calls to the Core AI gateway fail for 30 minutes (`ahanroba_ai_calls_total` by `prompt` and `outcome`: `unavailable`, `rejected`, `unusable`). Ahanroba keeps working on rule-based fallbacks, as the spec requires:

| Feature | Fallback |
|---|---|
| Natural-language search | Rule-based parser over the shared lexicon; results carry `degraded: true` and the UI says so |
| Result explanations | Field-matched reasons without AI text |
| Column mapping | Header heuristics; the user confirms the mapping as always |
| Personal lines | No personal line; the template still renders and the preview shows "without AI" |
| Template lint | Rule-based checks for pressure, false promises and sensitive terms |
| Reply classification | Unsubscribe words always win; other replies go to review as `other` |
| Missions | Distinguishes a temporary interruption from a request that needs personal review |

Search also bounds the query embedding and rerank (`AHANROBA_SEARCH_VECTOR_DEADLINE_S`) and answers from BM25 when Core's embedder is down; after a failed model download Core fails embedding calls fast for a minute before trying again.

## Check

1. Which outcome dominates: `sum by (prompt, outcome) (rate(ahanroba_ai_calls_total[15m]))`.
2. Core: `core_unavailable` log lines in the calling service, and Core's own AI logs. When the provider reports an exhausted daily quota, Core opens a circuit until the reset time instead of retrying, so `unavailable` jumps to 100% at once and recovers on its own at the reset. When the provider cannot be reached at all, Core stops calling it for 30 seconds after each failed round, and a TLS certificate error is not retried: a `CERTIFICATE_VERIFY_FAILED` detail means Core does not trust the CA of a proxy between it and the provider.
3. Provider configuration: `CORE_AI_PROVIDER`, the model ids and, in environments limited to free models, `CORE_AI_FREE_MODELS_ONLY` (a paid model id is rejected).

## Mitigate

- Quota: wait for the reset or raise the provider limit; nothing else is required.
- Provider outage: switch Core to a fallback model list (`CORE_AI_FALLBACK_MODELS`).
- After recovery, check the mission page and re-run any draft campaign previews that need personal lines.

## Mission recovery

The product labels a paused mission with its next step. **Check status** refreshes the saved record. It never starts a search. A matching permission or input error needs attention from an administrator or recruiter. Review the last decision before starting a replacement mission. Leave human pauses and pending approvals in place.

With the default scheduler, `mission_resume` runs every ten minutes. A paused mission is eligible once it has stayed unchanged for five minutes with an outage code, an HTTP 429 or a 5xx response. A mission without a prepared brief can retry planning. It must still reach a person for approval. Only a brief with a recorded approver and time can return to the running stage. A rejected brief, ambiguous confirmation, lack of permission, invalid input or cost problem remains outside the automatic queue.

The scheduler scans in groups of 500 and emits a request for each eligible mission. The `queued` count and its compatibility alias `resumed` measure those requests. Check the current mission status, outbox delivery and the agent run before concluding any work resumed. A separate agent scan, if used, reports `eligible` and `claimed` and also needs the bus. A claim verifies the current tenant, version, reason, age and approval under a row lock. The same transaction records the next planning or execution event. Replayed or superseded claims cannot restart a newer decision.

For an upgrade, pause the old recovery scheduler and its manual scan, drain the old agent worker and replace the internal API and agent together before re-enabling recovery. The agent uses its existing `ahanroba-agent` service identity. Old unversioned resume events are ignored. The next scan uses the saved version. If an approved mission remains running with no progress, review delivery and worker checkpoints before considering another attempt. Never force it to paused or invent an approval record.
