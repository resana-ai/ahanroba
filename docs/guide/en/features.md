# Ahanroba · Features

[Introduction](index.md) · **Features** · [AI agents](agents.md) · [Interfaces](interfaces.md) · [Deployment](deployment.md) · [فارسی](../fa/features.md)

Find people with customer support experience. Save the filters, inspect duplicate profiles and create a small pool. Draft a message for one recipient first and review both the source and permission to contact them.

<p align="center"><img src="../figures/features.svg" alt="First task, feature index and AI assistant" width="496"></p>

| Guide | Before you start |
| --- | --- |
| [Plan the next sourcing step](features.md#topic-sourcing-review) | Recruiters open the Ahanroba home page with an organization linked to Resana and Copilot enabled. |
| [Save a profile from the browser](features.md#topic-profile-capture) | Recruiters use Settings → Companion with the browser companion installed and connected to the correct workspace. |
| [Import existing records](features.md#topic-resume-import) | Recruiters open Imports → New import with authorized files and information about their source. |
| [Check a saved talent record](features.md#topic-talent-bank) | Recruiters open Talent bank to review people already on file with the organization. Use Search separately to look for new prospects. |
| [Find qualified profiles](features.md#topic-search-and-save) | Recruiters open Search with access to their own records. The Resana network requires separate availability. |
| [Run a sourcing mission](features.md#topic-agent-mission) | Recruiters start in Missions → New mission when the search agent is available. |
| [Organize a shortlist](features.md#topic-talent-pools) | Recruiters open Pools with a role and a list of possible candidates. |
| [Prepare an outreach campaign](features.md#topic-campaign-draft) | Recruiters begin in Campaigns → New campaign with a pool and an available sender. |
| [Review a campaign for release](features.md#topic-campaign-approval) | Authorized reviewers open Approvals after a recruiter submits a campaign. |
| [Review incoming replies](features.md#topic-reply-triage) | Recruiters open Inbox with access to incoming messages and campaign replies. |
| [Clear overdue follow-ups](features.md#topic-daily-follow-ups) | Recruiters open Tasks or the daily action list on the home page. |
| [Send a candidate to Kadr](features.md#topic-kadr-handoff) | Recruiters open a candidate record with consent to transfer, a usable contact and a linked Kadr workspace. |
| [Estimate sourcing capacity](features.md#topic-seat-allowance) | Open the organization’s Ahanroba plan in Core. Recruiter starts at one seat. Agency requires at least three. Prices are per seat for the selected term. |

![Ahanroba](../../images/workspace.png)

Ahanroba keeps saved prospects separate from campaign enrollments. Check the audience, sender and approval before starting outreach.

<a id="topic-sourcing-review"></a>

## Plan the next sourcing step

<p align="center"><img src="../figures/guide-sourcing-review.svg" alt="Plan the next sourcing step" width="496"></p>

Recruiters open the Ahanroba home page with an organization linked to Resana and Copilot enabled.

### Steps

1. Open the ready-made task for sourcing and review the proposed steps.
2. Confirm the organization before opening the plan in Resana.
3. Review its pool list against the role you need to fill.

### Worked example

Northwind is hiring a mobile designer. Leyla sees pools called Product design and Brand design in her sourcing review.

Check the role descriptions. If Product design covers mobile interfaces, inspect those members first. Opening the review should leave the campaign list unchanged.

### Check the result

Opening the plan sends no messages. If the organization is missing, ask an administrator to verify the shared Resana organization link.

> **Field note**
>
> Two pools can have similar titles. Compare their descriptions and visibility in Ahanroba before assigning a sourcing task to the team.

### Related API operations and tools

- [`GET /v1/pools`](../../../apps/web/public/reference/index.html?lang=en&product=ahanroba&section=api&item=get+%2Fv1%2Fpools)
- [`GET /v1/pools/{pool_id}/members`](../../../apps/web/public/reference/index.html?lang=en&product=ahanroba&section=api&item=get+%2Fv1%2Fpools%2F%7Bpool_id%7D%2Fmembers)
- [`ahanroba.list_pools`](../../../apps/web/public/reference/index.html?lang=en&product=ahanroba&section=tools&item=read+ahanroba.list_pools)
- [`ahanroba.list_pool_members`](../../../apps/web/public/reference/index.html?lang=en&product=ahanroba&section=tools&item=read+ahanroba.list_pool_members)

[Interactive chapter](../../explore.html?lang=en#guide/sourcing-review) · [All features](features.md)

<a id="topic-profile-capture"></a>

## Save a profile from the browser

<p align="center"><img src="../figures/guide-profile-capture.svg" alt="Save a profile from the browser" width="496"></p>

Recruiters use Settings → Companion with the browser companion installed and connected to the correct workspace.

### Steps

1. Open a LinkedIn, X or GitHub profile you are allowed to use.
2. Review the visible details in the companion, choose a pool and explicitly save the profile.

### Worked example

With permission to record the details, Darya saves a developer’s GitHub profile to the Platform engineering pool. His profile lists an older consulting role above his current work.

Confirm the current role, source and pool membership. If the contact status is unclear, keep the record out of outreach.

### Check the result

The record keeps its source. Check contact permission separately before outreach. An open profile alone does not establish consent.

> **Field note**
>
> A person can list a past role above a current project. Check the employer and dates in the preview and keep only the details you have permission to use.

### Related API operations and tools

- [`GET /v1/talent/{talent_id}/provenance`](../../../apps/web/public/reference/index.html?lang=en&product=ahanroba&section=api&item=get+%2Fv1%2Ftalent%2F%7Btalent_id%7D%2Fprovenance)
- [`GET /v1/talent/{talent_id}/contactability`](../../../apps/web/public/reference/index.html?lang=en&product=ahanroba&section=api&item=get+%2Fv1%2Ftalent%2F%7Btalent_id%7D%2Fcontactability)
- [`GET /v1/pools/{pool_id}/members`](../../../apps/web/public/reference/index.html?lang=en&product=ahanroba&section=api&item=get+%2Fv1%2Fpools%2F%7Bpool_id%7D%2Fmembers)
- [`ahanroba.get_talent`](../../../apps/web/public/reference/index.html?lang=en&product=ahanroba&section=tools&item=read+ahanroba.get_talent)
- [`ahanroba.list_pool_members`](../../../apps/web/public/reference/index.html?lang=en&product=ahanroba&section=tools&item=read+ahanroba.list_pool_members)

[Interactive chapter](../../explore.html?lang=en#guide/profile-capture) · [All features](features.md)

<a id="topic-resume-import"></a>

## Import existing records

<p align="center"><img src="../figures/guide-resume-import.svg" alt="Import existing records" width="496"></p>

Recruiters open Imports → New import with authorized files and information about their source.

### Steps

1. Name the import and specify the collection source, date range and contact basis.
2. Add the files, review the attestation and start the upload.
3. Open the import to follow its progress.

### Worked example

An exhibition organizer supplies 18 authorized résumés. Twelve came from the April event and six from the June event under different contact terms.

Create separate imports for the two events. Reconcile results against 12 and six individually, then inspect errors in the affected batch.

### Check the result

Review the result before placing people in a campaign. Leave uncertain contact permissions on hold until they are verified.

> **Field note**
>
> Separate files with different collection dates or contact permissions into distinct imports. That keeps each record tied to the right source.

### Related API operations and tools

- [`POST /v1/imports`](../../../apps/web/public/reference/index.html?lang=en&product=ahanroba&section=api&item=post+%2Fv1%2Fimports)
- [`GET /v1/imports/{batch_id}`](../../../apps/web/public/reference/index.html?lang=en&product=ahanroba&section=api&item=get+%2Fv1%2Fimports%2F%7Bbatch_id%7D)
- [`GET /v1/imports/{batch_id}/errors`](../../../apps/web/public/reference/index.html?lang=en&product=ahanroba&section=api&item=get+%2Fv1%2Fimports%2F%7Bbatch_id%7D%2Ferrors)

[Interactive chapter](../../explore.html?lang=en#guide/resume-import) · [All features](features.md)

<a id="topic-talent-bank"></a>

## Check a saved talent record

<p align="center"><img src="../figures/guide-talent-bank.svg" alt="Check a saved talent record" width="496"></p>

Recruiters open Talent bank to review people already on file with the organization. Use Search separately to look for new prospects.

### Steps

1. Enter a name, headline or skill.
2. Open Filters and choose a source or contactability status.
3. Select a person and compare Provenance with Contactability on the profile.

### Worked example

Leila filters the bank by Uploaded CV and opens Ava Carter’s profile. Ava belongs to the Product design pool, but her profile says Not contactable.

Leila checks the uploaded CV entry under Provenance and leaves Ava off the campaign. Pool membership alone gives no permission to send a message.

### Check the result

Provenance tells you where the information came from. Check which channels the profile allows before planning outreach. Leave anyone marked Not contactable out of the campaign.

> **Field note**
>
> If a familiar name is missing, set Status to Archived before importing the CV again. The default list hides archived records.

### Related API operations and tools

- [`GET /v1/talent`](../../../apps/web/public/reference/index.html?lang=en&product=ahanroba&section=api&item=get+%2Fv1%2Ftalent)
- [`GET /v1/talent/{talent_id}`](../../../apps/web/public/reference/index.html?lang=en&product=ahanroba&section=api&item=get+%2Fv1%2Ftalent%2F%7Btalent_id%7D)
- [`GET /v1/talent/{talent_id}/contactability`](../../../apps/web/public/reference/index.html?lang=en&product=ahanroba&section=api&item=get+%2Fv1%2Ftalent%2F%7Btalent_id%7D%2Fcontactability)
- [`ahanroba.list_records`](../../../apps/web/public/reference/index.html?lang=en&product=ahanroba&section=tools&item=read+ahanroba.list_records)
- [`ahanroba.get_talent`](../../../apps/web/public/reference/index.html?lang=en&product=ahanroba&section=tools&item=read+ahanroba.get_talent)

[Interactive chapter](../../explore.html?lang=en#guide/talent-bank) · [All features](features.md)

<a id="topic-search-and-save"></a>

## Find qualified profiles

<p align="center"><img src="../figures/guide-search-and-save.svg" alt="Find qualified profiles" width="496"></p>

Recruiters open Search with access to their own records. The Resana network requires separate availability.

### Steps

1. Enter a role or skill and refine the filters.
2. Compare your own records with the network tab where available.
3. Save the search or select results to add to a pool.

### Worked example

Omid looks for data analysts in Tehran. He searches his organization’s records first for “Data Analyst” and then for the Persian title.

Compare the people returned before adding both lists to a pool. Reopen the saved search to verify the chosen title and Tehran filter.

### Check the result

A saved search preserves your criteria. Review source and contact restrictions before moving from research to outreach.

> **Field note**
>
> A role may have both Persian and English titles. Try each spelling separately and compare source coverage before saving the search.

### Related API operations and tools

- [`POST /v1/search`](../../../apps/web/public/reference/index.html?lang=en&product=ahanroba&section=api&item=post+%2Fv1%2Fsearch)
- [`POST /v1/saved-searches`](../../../apps/web/public/reference/index.html?lang=en&product=ahanroba&section=api&item=post+%2Fv1%2Fsaved-searches)
- [`GET /v1/saved-searches`](../../../apps/web/public/reference/index.html?lang=en&product=ahanroba&section=api&item=get+%2Fv1%2Fsaved-searches)
- [`ahanroba.search_talent`](../../../apps/web/public/reference/index.html?lang=en&product=ahanroba&section=tools&item=read+ahanroba.search_talent)
- [`ahanroba.save_search`](../../../apps/web/public/reference/index.html?lang=en&product=ahanroba&section=tools&item=write+ahanroba.save_search)

[Interactive chapter](../../explore.html?lang=en#guide/search-and-save) · [All features](features.md)

<a id="topic-agent-mission"></a>

## Run a sourcing mission

<p align="center"><img src="../figures/guide-agent-mission.svg" alt="Run a sourcing mission" width="496"></p>

Recruiters start in Missions → New mission when the search agent is available.

### Steps

1. Give the mission a title and brief.
2. Separate required skills from preferences, set source limits, exclusions and how many people to assess.
3. Review the agent’s interpretation before approving the search.

### Worked example

For an analytics engineer, Raha requires SQL and treats experience with one reporting vendor as optional. She caps the search at 50 assessments.

If the interpreted brief makes that vendor mandatory, revise it before confirming. The assessment ceiling should still be 50.

### Check the result

Follow progress in the mission detail. Rewrite a rejected brief using job-related criteria and remove sensitive personal attributes.

> **Field note**
>
> If the first results are too narrow, move a preference such as experience with one vendor from the required list. Keep the assessment limit in place.

### Related API operations and tools

- [`POST /v1/missions`](../../../apps/web/public/reference/index.html?lang=en&product=ahanroba&section=api&item=post+%2Fv1%2Fmissions)
- [`GET /v1/missions/{mission_id}`](../../../apps/web/public/reference/index.html?lang=en&product=ahanroba&section=api&item=get+%2Fv1%2Fmissions%2F%7Bmission_id%7D)
- [`POST /v1/missions/{mission_id}/brief/confirm`](../../../apps/web/public/reference/index.html?lang=en&product=ahanroba&section=api&item=post+%2Fv1%2Fmissions%2F%7Bmission_id%7D%2Fbrief%2Fconfirm)
- [`ahanroba.get_mission`](../../../apps/web/public/reference/index.html?lang=en&product=ahanroba&section=tools&item=read+ahanroba.get_mission)

[Interactive chapter](../../explore.html?lang=en#guide/agent-mission) · [All features](features.md)

<a id="topic-talent-pools"></a>

## Organize a shortlist

<p align="center"><img src="../figures/guide-talent-pools.svg" alt="Organize a shortlist" width="496"></p>

Recruiters open Pools with a role and a list of possible candidates.

### Steps

1. Create a pool, enter its name and description, and choose private or team visibility.
2. Add selected profiles from Search.
3. Review each person’s stage before sharing with hiring managers.

### Worked example

Sophia collects ten product designers in a private pool. Two colleagues are ready to review the list, but the pool also contains profiles intended for her eyes only.

Keep the original private. If team sharing is permitted, create a separate team pool and confirm it contains only the profiles cleared for review.

### Check the result

The home page summarizes progress by pool and stage. Check visibility before sharing a shortlist outside the recruiting team.

> **Field note**
>
> A private pool may be absent for a colleague. Review its visibility and the permitted audience before expanding access.

### Related API operations and tools

- [`POST /v1/pools`](../../../apps/web/public/reference/index.html?lang=en&product=ahanroba&section=api&item=post+%2Fv1%2Fpools)
- [`POST /v1/pools/{pool_id}/members`](../../../apps/web/public/reference/index.html?lang=en&product=ahanroba&section=api&item=post+%2Fv1%2Fpools%2F%7Bpool_id%7D%2Fmembers)
- [`GET /v1/pools/{pool_id}/members`](../../../apps/web/public/reference/index.html?lang=en&product=ahanroba&section=api&item=get+%2Fv1%2Fpools%2F%7Bpool_id%7D%2Fmembers)
- [`ahanroba.create_pool`](../../../apps/web/public/reference/index.html?lang=en&product=ahanroba&section=tools&item=write+ahanroba.create_pool)
- [`ahanroba.list_pool_members`](../../../apps/web/public/reference/index.html?lang=en&product=ahanroba&section=tools&item=read+ahanroba.list_pool_members)

[Interactive chapter](../../explore.html?lang=en#guide/talent-pools) · [All features](features.md)

<a id="topic-campaign-draft"></a>

## Prepare an outreach campaign

<p align="center"><img src="../figures/guide-campaign-draft.svg" alt="Prepare an outreach campaign" width="496"></p>

Recruiters begin in Campaigns → New campaign with a pool and an available sender.

### Steps

1. Choose a goal, role title and audience pool.
2. Select the sender and message language, then create the draft.
3. Write the steps and inspect personalized samples and exclusions.

### Worked example

A draft for backend engineers opens with “I saw your work at” followed by the current employer. One sample has no employer on file.

Replace that line with a verified detail about the role. Preview the same person again and check for a complete sentence before submitting for review.

### Check the result

Submitting the preview requests approval. Review contact restrictions and unsubscribe exclusions before proceeding.

> **Field note**
>
> Inspect a sample with a missing company or title. Revise any sentence that would leave a blank or suggest a relationship you cannot verify.

### Related API operations and tools

- [`PUT /v1/campaigns/{campaign_id}/steps`](../../../apps/web/public/reference/index.html?lang=en&product=ahanroba&section=api&item=put+%2Fv1%2Fcampaigns%2F%7Bcampaign_id%7D%2Fsteps)
- [`POST /v1/campaigns/{campaign_id}/preview`](../../../apps/web/public/reference/index.html?lang=en&product=ahanroba&section=api&item=post+%2Fv1%2Fcampaigns%2F%7Bcampaign_id%7D%2Fpreview)
- [`ahanroba.write_campaign_messages`](../../../apps/web/public/reference/index.html?lang=en&product=ahanroba&section=tools&item=write+ahanroba.write_campaign_messages)
- [`ahanroba.preview_campaign`](../../../apps/web/public/reference/index.html?lang=en&product=ahanroba&section=tools&item=write+ahanroba.preview_campaign)

[Interactive chapter](../../explore.html?lang=en#guide/campaign-draft) · [All features](features.md)

<a id="topic-campaign-approval"></a>

## Review a campaign for release

<p align="center"><img src="../figures/guide-campaign-approval.svg" alt="Review a campaign for release" width="496"></p>

Authorized reviewers open Approvals after a recruiter submits a campaign.

### Steps

1. Check the sender, audience counts, exclusions and sample messages.
2. Review the sequence and any SMS cost.
3. Approve, reject or request changes with a note.

### Worked example

A service-team campaign starts with 40 people. The preview excludes four who opted out and three more without a usable contact channel.

The eligible audience should be 33. If the request still lists 40 recipients, ask for changes and explain the discrepancy in the review note.

### Check the result

The decision is recorded against the request. Request changes when the audience or wording needs correction before release.

> **Field note**
>
> The pool size can exceed the audience after exclusions. Check the remaining recipients and SMS estimate together before approving.

### Related API operations and tools

- [`GET /v1/approvals`](../../../apps/web/public/reference/index.html?lang=en&product=ahanroba&section=api&item=get+%2Fv1%2Fapprovals)
- [`GET /v1/campaigns/{campaign_id}`](../../../apps/web/public/reference/index.html?lang=en&product=ahanroba&section=api&item=get+%2Fv1%2Fcampaigns%2F%7Bcampaign_id%7D)
- [`POST /v1/approvals/{approval_id}/decision`](../../../apps/web/public/reference/index.html?lang=en&product=ahanroba&section=api&item=post+%2Fv1%2Fapprovals%2F%7Bapproval_id%7D%2Fdecision)
- [`ahanroba.list_approvals`](../../../apps/web/public/reference/index.html?lang=en&product=ahanroba&section=tools&item=read+ahanroba.list_approvals)
- [`ahanroba.get_campaign`](../../../apps/web/public/reference/index.html?lang=en&product=ahanroba&section=tools&item=read+ahanroba.get_campaign)

[Interactive chapter](../../explore.html?lang=en#guide/campaign-approval) · [All features](features.md)

<a id="topic-reply-triage"></a>

## Review incoming replies

<p align="center"><img src="../figures/guide-reply-triage.svg" alt="Review incoming replies" width="496"></p>

Recruiters open Inbox with access to incoming messages and campaign replies.

### Steps

1. Filter by campaign or replies needing review.
2. Read the original step and the reply together.
3. Correct the classification or select the responsible recruiter and a follow-up time.

### Worked example

A candidate replies “After June” to a question about when it would be convenient to talk. The recruiter sees the message among replies needing review.

Read the original question and assign a later follow-up to the recruiter. The reply leaves willingness to interview undecided.

### Check the result

The revised classification and assignment guide the next review. Check consent again before initiating further contact.

> **Field note**
>
> A short reply can refer to the previous message. Read the original question before treating a date or a one-word answer as interest.

### Related API operations and tools

- [`GET /v1/inbox/{reply_id}`](../../../apps/web/public/reference/index.html?lang=en&product=ahanroba&section=api&item=get+%2Fv1%2Finbox%2F%7Breply_id%7D)
- [`POST /v1/inbox/{reply_id}/assign`](../../../apps/web/public/reference/index.html?lang=en&product=ahanroba&section=api&item=post+%2Fv1%2Finbox%2F%7Breply_id%7D%2Fassign)
- [`ahanroba.list_replies`](../../../apps/web/public/reference/index.html?lang=en&product=ahanroba&section=tools&item=read+ahanroba.list_replies)

[Interactive chapter](../../explore.html?lang=en#guide/reply-triage) · [All features](features.md)

<a id="topic-daily-follow-ups"></a>

## Clear overdue follow-ups

<p align="center"><img src="../figures/guide-daily-follow-ups.svg" alt="Clear overdue follow-ups" width="496"></p>

Recruiters open Tasks or the daily action list on the home page.

### Steps

1. Choose Overdue or Today and filter to your assignments.
2. Open the person’s record, review the context and mark the task complete after the actual follow-up.
3. Create another task with a title, assignee and due date if needed.

### Worked example

Armin’s overdue list shows a reminder to check on Yara. Her latest reply asks the team to stop contacting her.

Review the contact restriction first. Record that the request was handled and close the reminder without initiating another conversation.

### Check the result

Completed work moves to Done. Reopen a task when further action is necessary.

> **Field note**
>
> Before acting on an overdue item, read the latest reply. A teammate may already have handled it or the person may have declined contact.

### Related API operations and tools

- [`GET /v1/tasks`](../../../apps/web/public/reference/index.html?lang=en&product=ahanroba&section=api&item=get+%2Fv1%2Ftasks)
- [`GET /v1/talent/{talent_id}/contactability`](../../../apps/web/public/reference/index.html?lang=en&product=ahanroba&section=api&item=get+%2Fv1%2Ftalent%2F%7Btalent_id%7D%2Fcontactability)
- [`PATCH /v1/tasks/{task_id}`](../../../apps/web/public/reference/index.html?lang=en&product=ahanroba&section=api&item=patch+%2Fv1%2Ftasks%2F%7Btask_id%7D)
- [`ahanroba.list_tasks`](../../../apps/web/public/reference/index.html?lang=en&product=ahanroba&section=tools&item=read+ahanroba.list_tasks)
- [`ahanroba.complete_task`](../../../apps/web/public/reference/index.html?lang=en&product=ahanroba&section=tools&item=write+ahanroba.complete_task)

[Interactive chapter](../../explore.html?lang=en#guide/daily-follow-ups) · [All features](features.md)

<a id="topic-kadr-handoff"></a>

## Send a candidate to Kadr

<p align="center"><img src="../figures/guide-kadr-handoff.svg" alt="Send a candidate to Kadr" width="496"></p>

Recruiters open a candidate record with consent to transfer, a usable contact and a linked Kadr workspace.

### Steps

1. Choose Send to Kadr and select an open job.
2. Check who receives it and review the response before trying again.

### Worked example

Niloofar agrees to be considered for the open Data Engineer job. With her permission and a usable contact on file, the recruiter selects the linked Kadr role. The browser loses the transfer response.

Check the transfer status and the job’s pipeline. If Niloofar already has an application there, use that record and avoid another handoff.

### Check the result

A successful transfer places the candidate in the job pipeline. An existing application is reported separately. Without a connection, use the manual handoff task.

> **Field note**
>
> If the browser loses the response, inspect the target role in Kadr for an existing record before retrying the transfer.

### Related API operations and tools

- [`GET /v1/kadr/jobs`](../../../apps/web/public/reference/index.html?lang=en&product=ahanroba&section=api&item=get+%2Fv1%2Fkadr%2Fjobs)
- [`POST /v1/talent/{talent_id}/kadr-transfer`](../../../apps/web/public/reference/index.html?lang=en&product=ahanroba&section=api&item=post+%2Fv1%2Ftalent%2F%7Btalent_id%7D%2Fkadr-transfer)
- [`POST /v1/talent/{talent_id}/kadr-status`](../../../apps/web/public/reference/index.html?lang=en&product=ahanroba&section=api&item=post+%2Fv1%2Ftalent%2F%7Btalent_id%7D%2Fkadr-status)
- [`ahanroba.list_kadr_jobs`](../../../apps/web/public/reference/index.html?lang=en&product=ahanroba&section=tools&item=read+ahanroba.list_kadr_jobs)
- [`ahanroba.check_kadr_status`](../../../apps/web/public/reference/index.html?lang=en&product=ahanroba&section=tools&item=write+ahanroba.check_kadr_status)

[Interactive chapter](../../explore.html?lang=en#guide/kadr-handoff) · [All features](features.md)

<a id="topic-seat-allowance"></a>

## Estimate sourcing capacity

<p align="center"><img src="../figures/guide-seat-allowance.svg" alt="Estimate sourcing capacity" width="496"></p>

Open the organization’s Ahanroba plan in Core. Recruiter starts at one seat. Agency requires at least three. Prices are per seat for the selected term.

### Steps

1. Compare the record limit, monthly network views, contact requests and campaign emails with your intended workload.
2. Recruiter includes 20,000 records, 200 views, 50 requests and 2,000 emails.
3. Agency includes 200,000 records, 1,000 views, 200 requests and 10,000 emails.

### Worked example

Three recruiters share an Agency workspace. They have used 930 of its 1,000 monthly network views and want to open 90 more profiles.

Only 70 views remain across the team. Select 70 profiles or fewer and defer the rest until the workspace has a renewed allowance.

### Check the result

Check the quoted seat total and the expiry date. When the subscription has expired, renew it and verify active entitlements before planning another campaign.

> **Field note**
>
> Use the actual organization allowance when estimating a campaign. Multiplying a shared quota by the number of seats can overstate capacity.

### Related API operations and tools

- [`GET /v1/usage`](../../../apps/web/public/reference/index.html?lang=en&product=ahanroba&section=api&item=get+%2Fv1%2Fusage)
- [`ahanroba.get_usage`](../../../apps/web/public/reference/index.html?lang=en&product=ahanroba&section=tools&item=read+ahanroba.get_usage)

[Interactive chapter](../../explore.html?lang=en#guide/seat-allowance) · [All features](features.md)

[Introduction](index.md) · **Features** · [AI agents](agents.md) · [Interfaces](interfaces.md) · [Deployment](deployment.md)
