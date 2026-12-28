# آهنربا · رابط‌ها

[معرفی](index.md) · [امکانات](features.md) · [دستیار و عامل‌ها](agents.md) · **رابط‌ها** · [راه‌اندازی](deployment.md) · [English](../en/interfaces.md)

کادر پرونده‌های منتخب را برای موقعیت مشخص دریافت می‌کند. در هسته فعالیت فهرست‌ها و معرفی‌های معرف را با رعایت قواعد تماس هر منبع مقایسه کنید.

<p align="center"><img src="../figures/connections.svg" alt="اتصال و تبادل رویداد" width="496"></p>

برای هر درخواست از نشانی سرویس همان محیط و توکن مختص مخاطب آن استفاده کنید. الگوی مسیر را با شناسهٔ پروندهٔ مجاز پر کنید. روش، پارامترها و پاسخ را در مرجع تعاملی بخوانید.

[مرجع تعاملی](../../../apps/web/public/reference/index.html) · [اتصال‌ها](../../explore.html?lang=fa#connections) · [فیلتر ابزارها](../../explore.html?lang=fa#tools)

## دامنه‌های دسترسی

خط تیره یعنی این ویژگی در شرح عمومی آن دامنه ثبت نشده است. مجوز مؤثر را در نشست جاری بررسی کنید.

| دامنه | کاربرد | دستیار | فقط کارکنان |
| --- | --- | --- | --- |
| `ahanroba.internal` | — | — | — |
| `ahanroba.talent:read` | دیدن پرونده‌ی استعدادها | بله | — |
| `ahanroba.talent:write` | ویرایش پرونده‌ی استعدادها | بله | — |
| `ahanroba.contacts:read` | دیدن اطلاعات تماس | — | — |
| `ahanroba.imports:write` | ورود استعدادها | — | — |
| `ahanroba.search:read` | جست‌وجوی استعداد | بله | — |
| `ahanroba.network:write` | درخواست تماس در شبکه‌ی رسانا | — | — |
| `ahanroba.pools:read` | دیدن استخرها | بله | — |
| `ahanroba.pools:write` | مدیریت استخرها | بله | — |
| `ahanroba.campaigns:read` | دیدن کمپین‌ها | بله | — |
| `ahanroba.campaigns:write` | اجرای کمپین‌ها | بله | — |
| `ahanroba.inbox:read` | خواندن پاسخ‌ها | بله | — |
| `ahanroba.inbox:write` | پاسخ به پیام‌ها | — | — |
| `ahanroba.missions:read` | دیدن مأموریت‌های جذب | بله | — |
| `ahanroba.missions:write` | شروع مأموریت جذب | بله | — |
| `ahanroba.compliance:read` | دیدن سوابق انطباق | بله | — |
| `ahanroba.compliance:write` | رسیدگی به انصراف و درخواست داده | — | — |
| `ahanroba.exports:write` | خروجی گرفتن از داده‌ها | — | — |
| `ahanroba.settings:write` | تغییر تنظیمات آهنربا | — | — |
| `ahanroba.ops:read` | دیدن عملیات | — | بله |
| `ahanroba.ops:write` | اجرای عملیات | — | بله |

## ابزارهای MCP

<p align="center"><img src="../figures/tools.svg" alt="گردش کار و ابزارها" width="496"></p>

ردیف‌ها کلاس هر ابزار را نشان می‌دهند. برای هر تغییر ابتدا سیاست همان ابزار و مراحل تأیید را بخوانید.

| ابزار | نوع | نیاز به فعال‌سازی در مرجع |
| --- | --- | --- |
| `ahanroba.start_campaign` | `outward` | خیر |
| `ahanroba.get_campaign` | `read` | خیر |
| `ahanroba.get_campaign_stats` | `read` | خیر |
| `ahanroba.get_compliance_summary` | `read` | خیر |
| `ahanroba.get_mission` | `read` | خیر |
| `ahanroba.get_mission_shortlist` | `read` | خیر |
| `ahanroba.get_my_preferences` | `read` | خیر |
| `ahanroba.get_pool` | `read` | خیر |
| `ahanroba.get_sourcing_report` | `read` | خیر |
| `ahanroba.get_talent` | `read` | خیر |
| `ahanroba.get_usage` | `read` | خیر |
| `ahanroba.list_approvals` | `read` | خیر |
| `ahanroba.list_campaign_people` | `read` | خیر |
| `ahanroba.list_campaigns` | `read` | خیر |
| `ahanroba.list_colleagues` | `read` | خیر |
| `ahanroba.list_kadr_jobs` | `read` | خیر |
| `ahanroba.list_merge_suggestions` | `read` | خیر |
| `ahanroba.list_message_templates` | `read` | خیر |
| `ahanroba.list_mission_templates` | `read` | خیر |
| `ahanroba.list_missions` | `read` | خیر |
| `ahanroba.list_notes` | `read` | خیر |
| `ahanroba.list_off_limits` | `read` | خیر |
| `ahanroba.list_pool_members` | `read` | خیر |
| `ahanroba.list_pools` | `read` | خیر |
| `ahanroba.list_records` | `read` | خیر |
| `ahanroba.list_replies` | `read` | خیر |
| `ahanroba.list_saved_searches` | `read` | خیر |
| `ahanroba.list_senders` | `read` | خیر |
| `ahanroba.list_tags` | `read` | خیر |
| `ahanroba.list_tasks` | `read` | خیر |
| `ahanroba.open_person_step` | `read` | خیر |
| `ahanroba.search_records` | `read` | خیر |
| `ahanroba.search_talent` | `read` | خیر |
| `ahanroba.add_note` | `write` | خیر |
| `ahanroba.add_to_pool` | `write` | خیر |
| `ahanroba.archive_records` | `write` | خیر |
| `ahanroba.check_kadr_status` | `write` | خیر |
| `ahanroba.check_message_template` | `write` | خیر |
| `ahanroba.complete_task` | `write` | خیر |
| `ahanroba.copy_campaign` | `write` | خیر |
| `ahanroba.create_message_template` | `write` | خیر |
| `ahanroba.create_pool` | `write` | خیر |
| `ahanroba.create_tag` | `write` | خیر |
| `ahanroba.create_task` | `write` | خیر |
| `ahanroba.dismiss_merge_suggestion` | `write` | خیر |
| `ahanroba.draft_campaign` | `write` | خیر |
| `ahanroba.draft_campaign_from_mission` | `write` | خیر |
| `ahanroba.import_talent` | `write` | خیر |
| `ahanroba.log_interaction` | `write` | خیر |
| `ahanroba.mark_do_not_contact` | `write` | خیر |
| `ahanroba.pause_campaign` | `write` | خیر |
| `ahanroba.preview_campaign` | `write` | خیر |
| `ahanroba.remove_from_pool` | `write` | خیر |
| `ahanroba.save_mission_template` | `write` | خیر |
| `ahanroba.save_search` | `write` | خیر |
| `ahanroba.send_to_kadr` | `write` | خیر |
| `ahanroba.set_personal_line` | `write` | خیر |
| `ahanroba.set_pool_stage` | `write` | خیر |
| `ahanroba.start_sourcing_mission` | `write` | خیر |
| `ahanroba.tag_records` | `write` | خیر |
| `ahanroba.update_campaign` | `write` | خیر |
| `ahanroba.update_message_template` | `write` | خیر |
| `ahanroba.update_note` | `write` | خیر |
| `ahanroba.update_pool` | `write` | خیر |
| `ahanroba.update_record` | `write` | خیر |
| `ahanroba.update_saved_search` | `write` | خیر |
| `ahanroba.update_task` | `write` | خیر |
| `ahanroba.write_campaign_messages` | `write` | خیر |

## رویدادها

| مسیر | نام‌های ثبت‌شده |
| --- | --- |
| انتشار | `ahanroba.talent.imported`, `ahanroba.shortlist.ready`, `ahanroba.campaign.replied`, `ahanroba.pool.stage_changed` |
| مصرف | `core.message.*`, `core.contact.unsubscribed`, `core.approval.decided`, `core.profile.*`, `core.consent.*`, `core.dsr.requested`, `core.member.*`, `core.user.deleted`, `core.entitlement.changed` |
| وب‌هوک | — |

پیش از تکرار تحویل، شناسهٔ رویداد و وضعیت مقصد را با هم ببینید. مشخصات یک رویداد به معنای وجود اتصال فعال در محیط شما نیست.

## عملیات HTTP

| روش | مسیر | عنوان در قرارداد |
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

[معرفی](index.md) · [امکانات](features.md) · [دستیار و عامل‌ها](agents.md) · **رابط‌ها** · [راه‌اندازی](deployment.md)
