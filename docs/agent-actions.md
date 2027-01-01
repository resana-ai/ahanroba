# What an assistant can do in Ahanroba

Written by `python scripts/agent_actions.py` from `apps/api/src/ahanroba_api/mcp`. A test compares it with the API's routes, so a new action needs a tool or a reason.

Classes: `read` looks. `write` changes something inside the company. `outward` reaches another person or changes what they see, and waits for a person's yes in Resana. `critical` is a person's own decision: the tool only returns the page.

Tools: 68.

## Tools

| Tool | Class | What it does |
| --- | --- | --- |
| `add_note` | write | Add a note to a person's record, for the team or private to the caller. |
| `add_to_pool` | write | Add own records or network references to a pool; never contacts anyone. |
| `archive_records` | write | Archive talent records so they leave the lists and searches. |
| `check_kadr_status` | write | Ask Kadr now where a person sent to it stands, and keep the answer on the record. |
| `check_message_template` | write | Check a message template against the outreach rules and keep the result on it. |
| `complete_task` | write | Mark a follow-up task done: the caller's own, or anyone's for people who edit records. |
| `copy_campaign` | write | Copy a campaign as a new draft with the same messages and audience. |
| `create_message_template` | write | Create a message template for campaigns: its kind, channel, language, subject and text. |
| `create_pool` | write | Create a talent pool. |
| `create_tag` | write | Create a tag for talent records; tag_records puts it on people. |
| `create_task` | write | Create a follow-up task, for the caller or a teammate, about a person or on its own. |
| `dismiss_merge_suggestion` | write | Mark a pair from list_merge_suggestions as two different people. |
| `draft_campaign` | write | Create a draft campaign for a pool, a mission's shortlist or chosen records. |
| `draft_campaign_from_mission` | write | Create a draft campaign from the people a person approved in a mission's shortlist. |
| `get_campaign` | read | One campaign: its status, sender and the messages it sends in order. |
| `get_campaign_stats` | read | How one campaign is doing: messages sent, delivered, opened and replied, per step and per channel, and how the replies were classified. |
| `get_compliance_summary` | read | Where the talent bank stands on consent: how many records can be contacted and on what basis, how many are unknown or do-not-contact, and what is due for deletion. |
| `get_mission` | read | One sourcing mission: the brief with its must-haves, where it searches, its budget, how far it got and the pool its shortlist goes to. |
| `get_mission_shortlist` | read | Shortlist of a mission with reasons, evidence, gaps and draft message. |
| `get_my_preferences` | read | The user's own language, calendar and how often saved searches alert. |
| `get_pool` | read | One talent pool: its description, who sees it and how many people stand at each stage. |
| `get_sourcing_report` | read | One of the sourcing reports over a period. |
| `get_talent` | read | One record with provenance, contactability, pools and a short timeline; never contact values. |
| `get_usage` | read | What the company used of its plan this month: records, searches, missions, messages and AI spend against the limits. |
| `import_talent` | write | Keep a profile the Resana browser overlay read on a site (LinkedIn, X, GitHub, Quera, a job board) as a talent record: the person, where it was read (source provider and url) and optionally the pool to put them in. |
| `list_approvals` | read | Campaigns and shortlists that wait for a decision, and who asked. |
| `list_campaign_people` | read | The people in a campaign: which step they are at, on which channel, and why it stopped for someone. |
| `list_campaigns` | read | Outreach campaigns with their goal (outreach, nurture, re_permission), status, audience size and whether they wait for an approval. |
| `list_colleagues` | read | The people of the company with their user id, name and role, to give a task or a record to. |
| `list_kadr_jobs` | read | Find non-confidential open or paused jobs in Kadr by title. |
| `list_merge_suggestions` | read | Pairs of talent records that may be the same person, with how sure the match is. |
| `list_message_templates` | read | The message templates campaigns are built from: kind, channel, language, the variables each fills in and whether it passed the compliance check. |
| `list_mission_templates` | read | The saved briefs a sourcing mission can start from. |
| `list_missions` | read | Sourcing missions with their status (draft, running, review, completed, cancelled, failed), progress and how many shortlist items wait for a decision. |
| `list_notes` | read | The team's notes on one talent record, and the user's own private ones. |
| `list_off_limits` | read | Companies whose people the team does not approach, with the reason and until when. |
| `list_pool_members` | read | The people in one pool with their engagement stage, headline and whether they can be contacted; filter by stage. |
| `list_pools` | read | The talent pools the caller can see, with how many people each holds and how many sit in each engagement stage. |
| `list_records` | read | List talent records newest first, narrowed by a word, status, tag, source, who may be contacted, or who has been quiet. |
| `list_replies` | read | Replies to outreach, each with its class (interested, not_now, not_interested, unsubscribe, auto_reply, other), whether a person must check the class and whether it was handled. |
| `list_saved_searches` | read | The caller's saved searches with their query and filters; pass a query to search_talent to run it again. |
| `list_senders` | read | The mailboxes, domains and SMS lines campaigns are sent from, with their health and daily limit. |
| `list_tags` | read | The tags of the company's talent bank with their ids and colors. |
| `list_tasks` | read | Follow-up tasks: the caller's own by default, or everyone's with mine=false. |
| `log_interaction` | write | Log a call, meeting or note on the timeline and create a follow-up task; sends nothing. |
| `mark_do_not_contact` | write | Mark a person as do-not-contact, for example after they asked on a call: every campaign and direct message stops for them. |
| `open_person_step` | read | Get the page where a person does what no assistant may: confirm_mission_brief, decide_mission_shortlist, cancel_mission, resume_or_cancel_campaign, take_person_out_of_campaign, decide_approval, read_or_sort_replies, message_a_person, see_contact_details_or_resume, record_lawful_basis, merge_or_split_records, delete_record_or_note, delete_pool, import_files, contact_network_person, export_records, handle_data_requests, set_up_sender, change_off_limits, change_company_settings, change_my_preferences. |
| `pause_campaign` | write | Pause a running campaign: nothing more is sent until a person resumes it in the web app. |
| `preview_campaign` | write | Check a campaign before it is submitted: how many people get it, who is left out and why, sample messages, rule problems and the SMS cost. |
| `remove_from_pool` | write | Take one person out of a pool. |
| `save_mission_template` | write | Save a sourcing brief with its must-haves and nice-to-haves to start missions from. |
| `save_search` | write | Save a search under a name, with an alert when new people match (none, daily or weekly). |
| `search_records` | read | Search sourcing missions this recruiter can open by title. |
| `search_talent` | read | Natural-language search over the org talent bank and the discoverable Resana network. |
| `send_to_kadr` | write | Hand a person from the talent bank to a job in Kadr, with the basis their data is held on: an application appears in that job's pipeline and nobody is messaged. |
| `set_personal_line` | write | Write the personal sentence one person gets in a campaign that has not started; an empty text brings the drafted one back. |
| `set_pool_stage` | write | Move pool members to an engagement stage, for example after a call; never contacts anyone. |
| `start_campaign` | outward | Submit a prepared campaign; first contact always waits for human approval. |
| `start_sourcing_mission` | write | Start a sourcing mission; it only searches and drafts, never sends. |
| `tag_records` | write | Put a tag on talent records or take it off (action tag or untag). |
| `update_campaign` | write | Change a campaign that has not started: its name, role, audience, sender or the note for the approver. |
| `update_message_template` | write | Change the name, subject or text of a message template. |
| `update_note` | write | Change the text of one of the user's own notes. |
| `update_pool` | write | Change a pool's name or description, whether the team sees it, or whether hiring managers do. |
| `update_record` | write | Correct a talent record: name, headline, city, years, skills, summary or the teammate who owns it. |
| `update_saved_search` | write | Change the name, filters or alert of one of the user's saved searches. |
| `update_task` | write | Change a follow-up task: its title, due date, who does it, or its status (open, done or cancelled). |
| `write_campaign_messages` | write | Replace the messages of a campaign that has not started: one to three steps with channel, days to wait, subject and text. |

## Actions of the pages

| Address | Tool | Class |
| --- | --- | --- |
| `GET /approvals` | `list_approvals` | read |
| `POST /approvals/{approval_id}/decision` | `open_person_step` | read |
| `GET /campaigns` | `list_campaigns` | read |
| `POST /campaigns` | `draft_campaign` | write |
| `GET /campaigns/{campaign_id}` | `get_campaign` | read |
| `PATCH /campaigns/{campaign_id}` | `update_campaign` | write |
| `POST /campaigns/{campaign_id}/cancel` | `open_person_step` | read |
| `POST /campaigns/{campaign_id}/clone` | `copy_campaign` | write |
| `GET /campaigns/{campaign_id}/enrollments` | `list_campaign_people` | read |
| `DELETE /campaigns/{campaign_id}/enrollments/{talent_id}` | `open_person_step` | read |
| `POST /campaigns/{campaign_id}/launch` | `start_campaign` | outward |
| `POST /campaigns/{campaign_id}/pause` | `pause_campaign` | write |
| `POST /campaigns/{campaign_id}/personal-lines` | `set_personal_line` | write |
| `POST /campaigns/{campaign_id}/preview` | `preview_campaign` | write |
| `POST /campaigns/{campaign_id}/resume` | `open_person_step` | read |
| `GET /campaigns/{campaign_id}/stats` | `get_campaign_stats` | read |
| `PUT /campaigns/{campaign_id}/steps` | `write_campaign_messages` | write |
| `GET /compliance/dsr` | `open_person_step` | read |
| `POST /compliance/queue/search` | `open_person_step` | read |
| `POST /compliance/re-permission` | `open_person_step` | read |
| `GET /compliance/retention` | `open_person_step` | read |
| `GET /compliance/summary` | `get_compliance_summary` | read |
| `GET /compliance/unknown` | `open_person_step` | read |
| `POST /exports` | `open_person_step` | read |
| `POST /follow-ups/search` | `list_records`, `list_tasks` | read |
| `POST /imports` | `open_person_step` | read |
| `GET /inbox` | `list_replies` | read |
| `GET /inbox/{reply_id}` | `open_person_step` | read |
| `POST /inbox/{reply_id}/assign` | `open_person_step` | read |
| `POST /inbox/{reply_id}/classify` | `open_person_step` | read |
| `POST /inbox/{reply_id}/confirm-return` | `open_person_step` | read |
| `GET /kadr/jobs` | `list_kadr_jobs` | read |
| `GET /me/settings` | `get_my_preferences` | read |
| `PATCH /me/settings` | `open_person_step` | read |
| `GET /members` | `list_colleagues` | read |
| `GET /merge-suggestions` | `list_merge_suggestions` | read |
| `POST /merge-suggestions/{suggestion_id}/dismiss` | `dismiss_merge_suggestion` | write |
| `GET /mission-templates` | `list_mission_templates` | read |
| `POST /mission-templates` | `save_mission_template` | write |
| `GET /missions` | `list_missions` | read |
| `POST /missions` | `start_sourcing_mission` | write |
| `GET /missions/{mission_id}` | `get_mission` | read |
| `POST /missions/{mission_id}/brief/confirm` | `open_person_step` | read |
| `POST /missions/{mission_id}/campaign` | `draft_campaign_from_mission` | write |
| `POST /missions/{mission_id}/cancel` | `open_person_step` | read |
| `GET /missions/{mission_id}/shortlist` | `get_mission_shortlist` | read |
| `POST /missions/{mission_id}/shortlist/bulk-decision` | `open_person_step` | read |
| `POST /missions/{mission_id}/shortlist/{item_id}/compare` | `open_person_step` | read |
| `POST /missions/{mission_id}/shortlist/{item_id}/decision` | `open_person_step` | read |
| `POST /network/contact-requests` | `open_person_step` | read |
| `POST /network/contact-requests/{request_id}/withdraw` | `open_person_step` | read |
| `DELETE /notes/{note_id}` | `open_person_step` | read |
| `PATCH /notes/{note_id}` | `update_note` | write |
| `GET /off-limits` | `list_off_limits` | read |
| `POST /off-limits` | `open_person_step` | read |
| `DELETE /off-limits/{entry_id}` | `open_person_step` | read |
| `GET /pools` | `list_pools` | read |
| `POST /pools` | `create_pool` | write |
| `DELETE /pools/{pool_id}` | `open_person_step` | read |
| `GET /pools/{pool_id}` | `get_pool` | read |
| `PATCH /pools/{pool_id}` | `update_pool` | write |
| `GET /pools/{pool_id}/members` | `list_pool_members` | read |
| `POST /pools/{pool_id}/members` | `add_to_pool` | write |
| `POST /pools/{pool_id}/members/stage` | `set_pool_stage` | write |
| `DELETE /pools/{pool_id}/members/{talent_ref}` | `remove_from_pool` | write |
| `GET /reports/{kind}` | `get_sourcing_report` | read |
| `GET /saved-searches` | `list_saved_searches` | read |
| `POST /saved-searches` | `save_search` | write |
| `PATCH /saved-searches/{saved_id}` | `update_saved_search` | write |
| `POST /search` | `search_talent` | read |
| `POST /search/parse` | `search_talent` | read |
| `GET /search/{search_id}` | `search_talent` | read |
| `GET /senders` | `list_senders` | read |
| `POST /senders` | `open_person_step` | read |
| `PATCH /senders/{sender_id}` | `open_person_step` | read |
| `GET /settings` | `open_person_step` | read |
| `PATCH /settings` | `open_person_step` | read |
| `GET /tags` | `list_tags` | read |
| `POST /tags` | `create_tag` | write |
| `GET /talent` | `list_records` | read |
| `POST /talent` | `import_talent` | write |
| `POST /talent/bulk` | `archive_records`, `tag_records` | write |
| `DELETE /talent/{talent_id}` | `open_person_step` | read |
| `GET /talent/{talent_id}` | `get_talent` | read |
| `PATCH /talent/{talent_id}` | `update_record` | write |
| `POST /talent/{talent_id}/archive` | `archive_records` | write |
| `GET /talent/{talent_id}/contactability` | `get_talent` | read |
| `GET /talent/{talent_id}/contacts` | `open_person_step` | read |
| `POST /talent/{talent_id}/do-not-contact` | `mark_do_not_contact` | write |
| `POST /talent/{talent_id}/interactions` | `log_interaction` | write |
| `POST /talent/{talent_id}/kadr-status` | `check_kadr_status` | write |
| `POST /talent/{talent_id}/kadr-transfer` | `send_to_kadr` | write |
| `POST /talent/{talent_id}/merge` | `open_person_step` | read |
| `POST /talent/{talent_id}/messages` | `open_person_step` | read |
| `GET /talent/{talent_id}/notes` | `list_notes` | read |
| `POST /talent/{talent_id}/notes` | `add_note` | write |
| `GET /talent/{talent_id}/provenance` | `get_talent` | read |
| `POST /talent/{talent_id}/provenance` | `open_person_step` | read |
| `GET /talent/{talent_id}/resume` | `open_person_step` | read |
| `POST /talent/{talent_id}/send-to-kadr` | `send_to_kadr` | write |
| `GET /talent/{talent_id}/timeline` | `get_talent` | read |
| `POST /talent/{talent_id}/unmerge` | `open_person_step` | read |
| `GET /tasks` | `list_tasks` | read |
| `POST /tasks` | `create_task` | write |
| `PATCH /tasks/{task_id}` | `update_task` | write |
| `GET /templates` | `list_message_templates` | read |
| `POST /templates` | `create_message_template` | write |
| `PATCH /templates/{template_id}` | `update_message_template` | write |
| `POST /templates/{template_id}/lint` | `check_message_template` | write |
| `GET /usage` | `get_usage` | read |

## Without a tool

| Address | Reason |
| --- | --- |
| `POST /ai/assist` | The help written into the pages; an assistant answers by itself. |
| `POST /ai/classify` | The help written into the pages; an assistant answers by itself. |
| `GET /exports/{export_id}` | Raw file bytes or a link to them: a tool never carries them. |
| `GET /imports` | It needs the right to import people (`ahanroba.imports:write`), which Resana's agents do not hold; asked for in the access list. `open_person_step` gives the page. |
| `GET /imports/{batch_id}` | It needs the right to import people (`ahanroba.imports:write`), which Resana's agents do not hold; asked for in the access list. `open_person_step` gives the page. |
| `POST /imports/{batch_id}/cancel` | It needs the right to import people (`ahanroba.imports:write`), which Resana's agents do not hold; asked for in the access list. `open_person_step` gives the page. |
| `POST /imports/{batch_id}/commit` | It needs the right to import people (`ahanroba.imports:write`), which Resana's agents do not hold; asked for in the access list. `open_person_step` gives the page. |
| `GET /imports/{batch_id}/errors` | It needs the right to import people (`ahanroba.imports:write`), which Resana's agents do not hold; asked for in the access list. `open_person_step` gives the page. |
| `GET /imports/{batch_id}/events` | It needs the right to import people (`ahanroba.imports:write`), which Resana's agents do not hold; asked for in the access list. `open_person_step` gives the page. |
| `POST /imports/{batch_id}/files` | Raw file bytes or a link to them: a tool never carries them. |
| `POST /imports/{batch_id}/files/{file_id}/complete` | Raw file bytes or a link to them: a tool never carries them. |
| `PUT /imports/{batch_id}/mapping` | It needs the right to import people (`ahanroba.imports:write`), which Resana's agents do not hold; asked for in the access list. `open_person_step` gives the page. |
| `POST /imports/{batch_id}/revert` | It needs the right to import people (`ahanroba.imports:write`), which Resana's agents do not hold; asked for in the access list. `open_person_step` gives the page. |
| `GET /me` | The signed-in person; every call already carries who it is for. |
| `GET /missions/{mission_id}/events` | The live progress of the page; `get_mission` answers with the same state. |
| `GET /network/contact-requests` | It needs the right to contact people on the network (`ahanroba.network:write`), which Resana's agents do not hold; asked for in the access list. `search_talent` finds them. |
| `GET /network/contact-requests/{request_id}` | It needs the right to contact people on the network (`ahanroba.network:write`), which Resana's agents do not hold; asked for in the access list. `search_talent` finds them. |
| `GET /network/profiles/{profile_id}` | It needs the right to contact people on the network (`ahanroba.network:write`), which Resana's agents do not hold; asked for in the access list. `search_talent` finds them. |
| `GET /notifications` | The bell of the page; Resana's own chat reads and marks a person's notices. |
| `POST /notifications/read` | The bell of the page; Resana's own chat reads and marks a person's notices. |
| `GET /ops/abuse-signals` | Only Resana's staff may do this. |
| `DELETE /ops/orgs/{org_id}/outreach-suspension` | Only Resana's staff may do this. |
| `POST /ops/orgs/{org_id}/outreach-suspension` | Only Resana's staff may do this. |
| `DELETE /saved-searches/{saved_id}` | Deleting is a person's step on the page. |
| `GET /senders/connections` | Mailboxes of the company with their addresses; a person picks one on the page. |
| `GET /senders/{sender_id}/health` | Part of `list_senders`. |
| `DELETE /tags/{tag_id}` | Deleting is a person's step on the page. |
| `GET /views` | A saved filter of a page; the list tools take the filters directly. |
| `POST /views` | A saved filter of a page; the list tools take the filters directly. |
| `DELETE /views/{view_id}` | A saved filter of a page; the list tools take the filters directly. |
