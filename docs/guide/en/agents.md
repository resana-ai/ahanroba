# Ahanroba · AI agents

[Introduction](index.md) · [Features](features.md) · **AI agents** · [Interfaces](interfaces.md) · [Deployment](deployment.md) · [فارسی](../fa/agents.md)

Find people with customer support experience. Save the filters, inspect duplicate profiles and create a small pool. Draft a message for one recipient first and review both the source and permission to contact them.

<p align="center"><img src="../figures/ai.svg" alt="Request, assistant and review" width="496"></p>

## Try this request

> Compare the talent pools I can see in Ahanroba. Suggest which pool to review for a support role and show missing evidence. Keep outreach paused.

Open Copilot and check the active account, product and workspace. Choose a record you can inspect yourself. If several records match, identify the intended one before continuing.

![Ahanroba](../../images/assistant-guide.png)

## Inspect Ahanroba sourcing pools

```mermaid
sequenceDiagram
    actor Person
    participant Run as Workflow
    participant P0 as Ahanroba
    Person->>Run: ahanroba_pools
    Note over Person,Run: Check account, permissions and inputs
    Run->>P0: list_pools
    P0-->>Run: Result or request for review
    Run-->>Person: Inspect the record and any outstanding decision
```

The diagram follows the published workflow definition. A free-form model request can choose a different route. Read the inputs and tool order below before starting.

Confirm the selected pool and exclusions after every import. Check prior replies and unsubscribes before approving any outreach. When the allocation is exhausted, wait for renewal or review the plan.

Recheck exclusions against the final campaign audience. Review the contact source, delivery window and sender account. Keep the campaign paused if the subscription has expired or a recipient has opted out.

## Registered workflows

### Check job and referral channels

`channel_review` · `resana.hire_copilot` · Tool sequence

**Inputs** `job`

1. `kadr.list_jobs`
2. `moaref.list_referable_jobs`
3. `ahanroba.list_pools`

### Inspect Ahanroba sourcing pools

`ahanroba_pools` · `resana.hire_copilot` · Tool sequence

**Inputs** —

1. `ahanroba.list_pools`

## Access and effects

<p align="center"><img src="../figures/access.svg" alt="Consent, scopes and restrictions" width="496"></p>

The list below describes registered tools. Product installation, consent, delegated scopes and the current role determine what a particular assistant can use. Direct product access and assistant access are checked separately.

`outward` × 1 · `read` × 32 · `write` × 35

For a proposed change, compare the destination, contents, subject and effect with the source. Decline a stale proposal. After approval, open the resulting record in the product. For external actions, check the separate delivery or acceptance receipt.

[Interface and permission inventory](interfaces.md)

## Connect a model in Core

Configure inference on the Core service. Supply the credential through the server's secret manager. Keep it out of the browser, repository, image and logs. Free routes depend on provider capacity and the models currently in its catalogue.

```dotenv
CORE_AI_FREE_MODELS_ONLY=true
CORE_AI_OPENROUTER_DATA_COLLECTION=deny
CORE_AI_TRACE_CONTENT=false
```

For OpenRouter, provide `CORE_AI_OPENROUTER_API_KEY` on the server. Use a synthetic record and inspect the selected route, usage, cost, result and run identifier. A guided workflow may complete entirely through tools. Look for the actual inference receipt to confirm a model call.

## When a run stops

| Symptom | Next check |
| --- | --- |
| Tool unavailable | Check installation, account, scope and consent in that order. |
| Waiting for a decision | Inspect the revision, the eligible reviewer and required votes. |
| Incomplete model response | Keep the original draft. Inspect the finish reason and route capacity. |
| Unknown outcome after retry | Read the run history and target record before submitting another change. |

Separate import lag from search latency. Trace an allowed profile from the import worker to a pool and search result. If records exist but are invisible, inspect indexing progress and pool visibility before importing the same file again.

[Introduction](index.md) · [Features](features.md) · **AI agents** · [Interfaces](interfaces.md) · [Deployment](deployment.md)
