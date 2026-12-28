# Ahanroba · Interfaces

[Introduction](index.md) · [Features](features.md) · [AI agents](agents.md) · **Interfaces** · [Deployment](deployment.md) · [فارسی](../fa/interfaces.md)

Kadr receives selected profiles for a specific opening. Compare pool activity and Moaref referrals through Core while keeping each source's contact rules.

<p align="center"><img src="../figures/connections.svg" alt="Service handoff and event delivery" width="496"></p>

Use the service base URL and audience-bound token for the target environment. Substitute identifiers from an authorized record. Inspect parameters, request fields and response types in the interactive reference before sending a request.

[Interactive reference](../../../apps/web/public/reference/index.html) · [Connections](../../explore.html?lang=en#connections) · [Filter tools](../../explore.html?lang=en#tools)

## Declared scopes

A dash means the public entry does not assert that flag. Verify effective permissions for the current session.

| Scope | Purpose | Assistant | Staff only |
| --- | --- | --- | --- |
| `ahanroba.internal` | — | — | — |
| `ahanroba.talent:read` | See talent records | Yes | — |
| `ahanroba.talent:write` | Edit talent records | Yes | — |
| `ahanroba.contacts:read` | See contact details | — | — |
| `ahanroba.imports:write` | Import talent | — | — |
| `ahanroba.search:read` | Search talent | Yes | — |
| `ahanroba.network:write` | Contact people on the Resana network | — | — |
| `ahanroba.pools:read` | See talent pools | Yes | — |
| `ahanroba.pools:write` | Manage talent pools | Yes | — |
| `ahanroba.campaigns:read` | See campaigns | Yes | — |
| `ahanroba.campaigns:write` | Run campaigns | Yes | — |
| `ahanroba.inbox:read` | Read replies | Yes | — |
| `ahanroba.inbox:write` | Answer replies | — | — |
| `ahanroba.missions:read` | See sourcing missions | Yes | — |
| `ahanroba.missions:write` | Start sourcing missions | Yes | — |
| `ahanroba.compliance:read` | See compliance records | Yes | — |
| `ahanroba.compliance:write` | Handle opt-outs and data requests | — | — |
| `ahanroba.exports:write` | Export data | — | — |
| `ahanroba.settings:write` | Change Ahanroba settings | — | — |
| `ahanroba.ops:read` | See operations | — | Yes |
| `ahanroba.ops:write` | Run operations | — | Yes |

## MCP tools

<p align="center"><img src="../figures/tools.svg" alt="Workflow, tools and verification" width="496"></p>

Each row names a tool and its declared class. Read the tool policy and approval steps before a change.

| Tool | Class | Activation indicated in the reference |
| --- | --- | --- |
| `ahanroba.start_campaign` | `outward` | No |
| `ahanroba.get_campaign` | `read` | No |
| `ahanroba.get_campaign_stats` | `read` | No |
| `ahanroba.get_compliance_summary` | `read` | No |
| `ahanroba.get_mission` | `read` | No |
| `ahanroba.get_mission_shortlist` | `read` | No |
| `ahanroba.get_my_preferences` | `read` | No |
| `ahanroba.get_pool` | `read` | No |
| `ahanroba.get_sourcing_report` | `read` | No |
| `ahanroba.get_talent` | `read` | No |
| `ahanroba.get_usage` | `read` | No |
| `ahanroba.list_approvals` | `read` | No |
| `ahanroba.list_campaign_people` | `read` | No |
| `ahanroba.list_campaigns` | `read` | No |
| `ahanroba.list_colleagues` | `read` | No |
| `ahanroba.list_kadr_jobs` | `read` | No |
| `ahanroba.list_merge_suggestions` | `read` | No |
| `ahanroba.list_message_templates` | `read` | No |
| `ahanroba.list_mission_templates` | `read` | No |
| `ahanroba.list_missions` | `read` | No |
| `ahanroba.list_notes` | `read` | No |
| `ahanroba.list_off_limits` | `read` | No |
| `ahanroba.list_pool_members` | `read` | No |
| `ahanroba.list_pools` | `read` | No |
| `ahanroba.list_records` | `read` | No |
| `ahanroba.list_replies` | `read` | No |
| `ahanroba.list_saved_searches` | `read` | No |
| `ahanroba.list_senders` | `read` | No |
| `ahanroba.list_tags` | `read` | No |
| `ahanroba.list_tasks` | `read` | No |
| `ahanroba.open_person_step` | `read` | No |
| `ahanroba.search_records` | `read` | No |
| `ahanroba.search_talent` | `read` | No |
| `ahanroba.add_note` | `write` | No |
| `ahanroba.add_to_pool` | `write` | No |
| `ahanroba.archive_records` | `write` | No |
| `ahanroba.check_kadr_status` | `write` | No |
| `ahanroba.check_message_template` | `write` | No |
| `ahanroba.complete_task` | `write` | No |
| `ahanroba.copy_campaign` | `write` | No |
| `ahanroba.create_message_template` | `write` | No |
| `ahanroba.create_pool` | `write` | No |
| `ahanroba.create_tag` | `write` | No |
| `ahanroba.create_task` | `write` | No |
| `ahanroba.dismiss_merge_suggestion` | `write` | No |
| `ahanroba.draft_campaign` | `write` | No |
| `ahanroba.draft_campaign_from_mission` | `write` | No |
| `ahanroba.import_talent` | `write` | No |
| `ahanroba.log_interaction` | `write` | No |
| `ahanroba.mark_do_not_contact` | `write` | No |
| `ahanroba.pause_campaign` | `write` | No |
| `ahanroba.preview_campaign` | `write` | No |
| `ahanroba.remove_from_pool` | `write` | No |
| `ahanroba.save_mission_template` | `write` | No |
| `ahanroba.save_search` | `write` | No |
| `ahanroba.send_to_kadr` | `write` | No |
| `ahanroba.set_personal_line` | `write` | No |
| `ahanroba.set_pool_stage` | `write` | No |
| `ahanroba.start_sourcing_mission` | `write` | No |
| `ahanroba.tag_records` | `write` | No |
| `ahanroba.update_campaign` | `write` | No |
| `ahanroba.update_message_template` | `write` | No |
| `ahanroba.update_note` | `write` | No |
| `ahanroba.update_pool` | `write` | No |
| `ahanroba.update_record` | `write` | No |
| `ahanroba.update_saved_search` | `write` | No |
| `ahanroba.update_task` | `write` | No |
| `ahanroba.write_campaign_messages` | `write` | No |

## Events

| Direction | Published contract names |
| --- | --- |
| Publishes | `ahanroba.talent.imported`, `ahanroba.shortlist.ready`, `ahanroba.campaign.replied`, `ahanroba.pool.stage_changed` |
| Consumes | `core.message.*`, `core.contact.unsubscribed`, `core.approval.decided`, `core.profile.*`, `core.consent.*`, `core.dsr.requested`, `core.member.*`, `core.user.deleted`, `core.entitlement.changed` |
| Webhooks | — |

Match the event identifier to the receiving record before replaying a delivery. Confirm the connection separately for this installation.

## HTTP operations

| Method | Path | Operation |
| --- | --- | --- |
| `POST` | `/v1/ai/assist` | Assist Page |
| `POST` | `/v1/ai/classify` | Classify Items |
| `GET` | `/v1/approvals` | Approvals |
| `POST` | `/v1/approvals/{approval_id}/decision` | Decide |
| `GET` | `/v1/campaigns` | List Campaigns |
| `POST` | `/v1/campaigns` | Create Campaign |
| `GET` | `/v1/campaigns/{campaign_id}` | Get Campaign |
| `PATCH` | `/v1/campaigns/{campaign_id}` | Patch Campaign |
| `POST` | `/v1/campaigns/{campaign_id}/cancel` | Cancel |
| `POST` | `/v1/campaigns/{campaign_id}/clone` | Clone |
| `GET` | `/v1/campaigns/{campaign_id}/enrollments` | Enrollments |
| `DELETE` | `/v1/campaigns/{campaign_id}/enrollments/{talent_id}` | Remove Enrollment |
| `POST` | `/v1/campaigns/{campaign_id}/launch` | Launch |
| `POST` | `/v1/campaigns/{campaign_id}/pause` | Pause |
| `POST` | `/v1/campaigns/{campaign_id}/personal-lines` | Personal Line |
| `POST` | `/v1/campaigns/{campaign_id}/preview` | Preview |
| `POST` | `/v1/campaigns/{campaign_id}/resume` | Resume |
| `GET` | `/v1/campaigns/{campaign_id}/stats` | Stats |
| `PUT` | `/v1/campaigns/{campaign_id}/steps` | Steps |
| `GET` | `/v1/compliance/dsr` | Dsr |
| `POST` | `/v1/compliance/queue/search` | Search Queue |
| `POST` | `/v1/compliance/re-permission` | Re Permission |
| `GET` | `/v1/compliance/retention` | Retention |
| `GET` | `/v1/compliance/summary` | Summary |
| `GET` | `/v1/compliance/unknown` | Unknown |
| `POST` | `/v1/exports` | Create Export |
| `GET` | `/v1/exports/{export_id}` | Get Export |
| `POST` | `/v1/follow-ups/search` | Search Follow Ups |
| `GET` | `/v1/imports` | List Imports |
| `POST` | `/v1/imports` | Create Import |
| `GET` | `/v1/imports/{batch_id}` | Get Import |
| `POST` | `/v1/imports/{batch_id}/cancel` | Cancel |
| `POST` | `/v1/imports/{batch_id}/commit` | Commit |
| `GET` | `/v1/imports/{batch_id}/errors` | Errors |
| `GET` | `/v1/imports/{batch_id}/events` | Import Events |
| `POST` | `/v1/imports/{batch_id}/files` | Import Files |
| `POST` | `/v1/imports/{batch_id}/files/{file_id}/complete` | Complete File |
| `PUT` | `/v1/imports/{batch_id}/mapping` | Mapping |
| `POST` | `/v1/imports/{batch_id}/revert` | Revert |
| `GET` | `/v1/inbox` | Inbox |
| `GET` | `/v1/inbox/{reply_id}` | Reply |
| `POST` | `/v1/inbox/{reply_id}/assign` | Assign |
| `POST` | `/v1/inbox/{reply_id}/classify` | Classify |
| `GET` | `/v1/kadr/jobs` | Kadr Jobs |
| `GET` | `/v1/me` | Me |
| `GET` | `/v1/me/settings` | My Settings |
| `PATCH` | `/v1/me/settings` | Patch My Settings |
| `GET` | `/v1/members` | Members |
| `GET` | `/v1/merge-suggestions` | Merge Suggestions |
| `POST` | `/v1/merge-suggestions/{suggestion_id}/dismiss` | Dismiss |
| `GET` | `/v1/mission-templates` | Mission Templates |
| `POST` | `/v1/mission-templates` | Create Mission Template |
| `GET` | `/v1/missions` | Missions |
| `POST` | `/v1/missions` | Create Mission |
| `GET` | `/v1/missions/{mission_id}` | Mission |
| `POST` | `/v1/missions/{mission_id}/brief/confirm` | Confirm |
| `POST` | `/v1/missions/{mission_id}/campaign` | Mission Campaign |
| `POST` | `/v1/missions/{mission_id}/cancel` | Cancel Mission |
| `GET` | `/v1/missions/{mission_id}/events` | Mission Events |
| `GET` | `/v1/missions/{mission_id}/shortlist` | Shortlist |
| `POST` | `/v1/missions/{mission_id}/shortlist/bulk-decision` | Bulk Decision |
| `POST` | `/v1/missions/{mission_id}/shortlist/{item_id}/compare` | Compare visible evidence against alternative criteria without changing the mission |
| `POST` | `/v1/missions/{mission_id}/shortlist/{item_id}/decision` | Decision |
| `GET` | `/v1/network/contact-requests` | Contact Requests |
| `POST` | `/v1/network/contact-requests` | Request Contact |
| `GET` | `/v1/network/contact-requests/{request_id}` | Contact Request |
| `POST` | `/v1/network/contact-requests/{request_id}/withdraw` | Withdraw |
| `GET` | `/v1/network/profiles/{profile_id}` | Network Profile |
| `DELETE` | `/v1/notes/{note_id}` | Delete Note |
| `PATCH` | `/v1/notes/{note_id}` | Patch Note |
| `GET` | `/v1/notifications` | Notifications |
| `POST` | `/v1/notifications/read` | Mark Read |
| `GET` | `/v1/off-limits` | Off Limits |
| `POST` | `/v1/off-limits` | Add Off Limits |
| `DELETE` | `/v1/off-limits/{entry_id}` | Remove Off Limits |
| `GET` | `/v1/ops/abuse-signals` | Abuse Signals |
| `DELETE` | `/v1/ops/orgs/{org_id}/outreach-suspension` | Lift |
| `POST` | `/v1/ops/orgs/{org_id}/outreach-suspension` | Suspend |
| `GET` | `/v1/pools` | List Pools |
| `POST` | `/v1/pools` | Create Pool |
| `DELETE` | `/v1/pools/{pool_id}` | Delete Pool |
| `GET` | `/v1/pools/{pool_id}` | Get Pool |
| `PATCH` | `/v1/pools/{pool_id}` | Patch Pool |
| `GET` | `/v1/pools/{pool_id}/members` | Members |
| `POST` | `/v1/pools/{pool_id}/members` | Add Members |
| `POST` | `/v1/pools/{pool_id}/members/stage` | Move Members |
| `DELETE` | `/v1/pools/{pool_id}/members/{talent_ref}` | Remove Member |
| `POST` | `/v1/public/link-requests` | Link Requests |
| `GET` | `/v1/public/preferences/{token}` | Page |
| `POST` | `/v1/public/preferences/{token}` | Update |
| `POST` | `/v1/public/preferences/{token}/data-request` | Data Request |
| `POST` | `/v1/public/preferences/{token}/otp` | Otp |
| `POST` | `/v1/public/preferences/{token}/unsubscribe` | One Click |
| `GET` | `/v1/public/r/{token}` | One Tap |
| `GET` | `/v1/reports/{kind}` | Report |
| `GET` | `/v1/saved-searches` | Saved |
| `POST` | `/v1/saved-searches` | Create Saved |
| `DELETE` | `/v1/saved-searches/{saved_id}` | Delete Saved |
| `PATCH` | `/v1/saved-searches/{saved_id}` | Patch Saved |
| `POST` | `/v1/search` | Search |
| `POST` | `/v1/search/parse` | Parse |
| `GET` | `/v1/search/{search_id}` | Search Page |
| `GET` | `/v1/senders` | Senders |
| `POST` | `/v1/senders` | Create Sender |
| `GET` | `/v1/senders/connections` | Sender Connections |
| `PATCH` | `/v1/senders/{sender_id}` | Patch Sender |
| `GET` | `/v1/senders/{sender_id}/health` | Sender Health |
| `GET` | `/v1/settings` | Get Settings |
| `PATCH` | `/v1/settings` | Patch Settings |
| `GET` | `/v1/tags` | Tags |
| `POST` | `/v1/tags` | Create Tag |
| `DELETE` | `/v1/tags/{tag_id}` | Delete Tag |
| `GET` | `/v1/talent` | List Talent |
| `POST` | `/v1/talent` | Create Talent |
| `POST` | `/v1/talent/bulk` | Bulk |
| `DELETE` | `/v1/talent/{talent_id}` | Delete Talent |
| `GET` | `/v1/talent/{talent_id}` | Get Talent |
| `PATCH` | `/v1/talent/{talent_id}` | Patch Talent |
| `POST` | `/v1/talent/{talent_id}/archive` | Archive |
| `GET` | `/v1/talent/{talent_id}/contactability` | Contactability |
| `GET` | `/v1/talent/{talent_id}/contacts` | Contacts |
| `POST` | `/v1/talent/{talent_id}/do-not-contact` | Do Not Contact |
| `POST` | `/v1/talent/{talent_id}/interactions` | Interaction |
| `POST` | `/v1/talent/{talent_id}/kadr-status` | Kadr Status |
| `POST` | `/v1/talent/{talent_id}/kadr-transfer` | Kadr Transfer |
| `POST` | `/v1/talent/{talent_id}/merge` | Merge |
| `POST` | `/v1/talent/{talent_id}/messages` | Direct Message |
| `GET` | `/v1/talent/{talent_id}/notes` | Notes |
| `POST` | `/v1/talent/{talent_id}/notes` | Add Note |
| `GET` | `/v1/talent/{talent_id}/provenance` | Provenance |
| `POST` | `/v1/talent/{talent_id}/provenance` | Add Provenance |
| `GET` | `/v1/talent/{talent_id}/resume` | Resume |
| `POST` | `/v1/talent/{talent_id}/send-to-kadr` | Send To Kadr |
| `GET` | `/v1/talent/{talent_id}/timeline` | Timeline |
| `POST` | `/v1/talent/{talent_id}/unmerge` | Unmerge |
| `GET` | `/v1/tasks` | Tasks |
| `POST` | `/v1/tasks` | Create Task |
| `PATCH` | `/v1/tasks/{task_id}` | Patch Task |
| `GET` | `/v1/templates` | Templates |
| `POST` | `/v1/templates` | Create Template |
| `PATCH` | `/v1/templates/{template_id}` | Patch Template |
| `POST` | `/v1/templates/{template_id}/lint` | Lint Template |
| `GET` | `/v1/usage` | Usage |
| `GET` | `/v1/views` | Views |
| `POST` | `/v1/views` | Create View |
| `DELETE` | `/v1/views/{view_id}` | Delete View |
| `GET` | `/v1/webhooks` | List Webhooks |
| `POST` | `/v1/webhooks` | Create Webhook |
| `DELETE` | `/v1/webhooks/{webhook_id}` | Delete Webhook |
| `GET` | `/v1/webhooks/{webhook_id}` | Get Webhook |
| `PATCH` | `/v1/webhooks/{webhook_id}` | Patch Webhook |
| `GET` | `/v1/webhooks/{webhook_id}/deliveries` | Deliveries |
| `POST` | `/v1/webhooks/{webhook_id}/deliveries/{delivery_id}/retry` | Retry Delivery |
| `POST` | `/v1/webhooks/{webhook_id}/rotate-secret` | Rotate Secret |
| `POST` | `/v1/webhooks/{webhook_id}/test` | Test Webhook |

[Introduction](index.md) · [Features](features.md) · [AI agents](agents.md) · **Interfaces** · [Deployment](deployment.md)
