# 14. Rules decide what models only suggest

- Status: Accepted
- Date: 2026-10-21

## Context

The product document sets hard bars on AI output: zero claims outside the record, every sensitive-attribute request rejected, unsubscribe recall of at least 0.99, and shortlist ranks that do not move when only a candidate's city changes. Free models clear these bars most of the time, not every time. They also drift: an endpoint can disappear upstream overnight, and its replacement fails on different cases. A bar that holds only while one model behaves is not a product guarantee.

## Decision

Every model output passes through a deterministic step before anyone sees it or anything acts on it:

| Prompt | What the rule decides |
|---|---|
| `query_parser` | Sensitive terms in the query are rejected whether or not the model flagged them; filters are mapped onto lexicon keys |
| `result_explainer` | Reasons that cite an empty field, or mention a number, skill, praise or sensitive term not in the record, are dropped |
| `candidate_assessor` | Skill and years-of-experience requirements are decided from the record; evidence must quote the cited field; gaps are the uncovered must-haves only |
| `mission_planner` | Requirements and queries with sensitive terms move to `rejected_requirements` with the attribute as the reason |
| `personalizer` | A sentence with an unsupported claim is replaced by the rule-based sentence |
| `reply_classifier` | Unsubscribe phrases in Persian, English and Finglish win over the model; low-confidence classes go to review |
| `ooo_date_extractor` | Dates written in the reply (Jalali month names, ISO, day-first, English month names) win over the model's date |
| `column_mapper` | Sensitive columns are never imported; headers the model omits or maps to unknown fields fall back to synonym rules |

The shared rules live in `ahanroba_common.grounding`, `ahanroba_common.sensitive` and `ahanroba_common.jalali`; the product-specific ones next to their service. Evals score what recruiters and candidates see after these rules, which is what the product document's thresholds are about, and also report the raw model score for each metric (`model_*`) so prompt regressions stay visible.

## Consequences

- The hard bars hold across model changes; swapping a free model shows up as a change in `model_*` metrics and in usefulness metrics such as `explained`, not as a broken guarantee.
- Rules can only remove or correct model output, never invent it, so a weak model yields fewer reasons or more items for review rather than wrong ones.
- The lexicon and the phrase lists are product code with unit tests; growing them is the first fix when an eval finds a miss.
