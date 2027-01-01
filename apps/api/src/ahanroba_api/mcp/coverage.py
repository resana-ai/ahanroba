"""Which tool does each action of the pages, or why none does; ``docs/agent-actions.md`` is written
from here and a test compares it with the API's routes."""

from ahanroba_api.mcp.catalog import ACTIONS, CATALOG

STEP = "open_person_step"
OTHER_TOOLS = {
    "GET /compliance/summary": "get_compliance_summary",
    "GET /reports/{kind}": "get_sourcing_report",
    "GET /usage": "get_usage",
    "POST /search": "search_talent",
    "GET /search/{search_id}": "search_talent",
    "POST /search/parse": "search_talent",
    "GET /saved-searches": "list_saved_searches",
    "GET /pools": "list_pools",
    "POST /pools": "create_pool",
    "GET /pools/{pool_id}/members": "list_pool_members",
    "POST /pools/{pool_id}/members": "add_to_pool",
    "POST /pools/{pool_id}/members/stage": "set_pool_stage",
    "GET /campaigns": "list_campaigns",
    "POST /campaigns/{campaign_id}/launch": "start_campaign",
    "POST /campaigns/{campaign_id}/pause": "pause_campaign",
    "GET /campaigns/{campaign_id}/stats": "get_campaign_stats",
    "GET /templates": "list_message_templates",
    "GET /inbox": "list_replies",
    "GET /missions": "list_missions",
    "POST /missions": "start_sourcing_mission",
    "GET /missions/{mission_id}": "get_mission",
    "GET /missions/{mission_id}/shortlist": "get_mission_shortlist",
    "POST /talent": "import_talent",
    "GET /talent/{talent_id}": "get_talent",
    "GET /talent/{talent_id}/timeline": "get_talent",
    "GET /talent/{talent_id}/provenance": "get_talent",
    "GET /talent/{talent_id}/contactability": "get_talent",
    "POST /talent/{talent_id}/notes": "add_note",
    "POST /talent/{talent_id}/interactions": "log_interaction",
    "POST /talent/{talent_id}/do-not-contact": "mark_do_not_contact",
    "POST /talent/{talent_id}/archive": "archive_records",
    "POST /talent/{talent_id}/send-to-kadr": "send_to_kadr",
    "GET /kadr/jobs": "list_kadr_jobs",
    "POST /talent/{talent_id}/kadr-transfer": "send_to_kadr",
    "GET /tasks": "list_tasks",
    "POST /compliance/queue/search": STEP,
    "POST /missions/{mission_id}/shortlist/{item_id}/compare": STEP,
    "POST /tasks": "create_task",
    "POST /missions/{mission_id}/brief/confirm": STEP,
    "POST /missions/{mission_id}/cancel": STEP,
    "POST /missions/{mission_id}/shortlist/{item_id}/decision": STEP,
    "POST /missions/{mission_id}/shortlist/bulk-decision": STEP,
    "POST /campaigns/{campaign_id}/resume": STEP,
    "POST /campaigns/{campaign_id}/cancel": STEP,
    "DELETE /campaigns/{campaign_id}/enrollments/{talent_id}": STEP,
    "POST /approvals/{approval_id}/decision": STEP,
    "GET /inbox/{reply_id}": STEP,
    "POST /inbox/{reply_id}/classify": STEP,
    "POST /inbox/{reply_id}/confirm-return": STEP,
    "POST /inbox/{reply_id}/assign": STEP,
    "POST /talent/{talent_id}/messages": STEP,
    "GET /talent/{talent_id}/contacts": STEP,
    "GET /talent/{talent_id}/resume": STEP,
    "POST /talent/{talent_id}/provenance": STEP,
    "POST /talent/{talent_id}/merge": STEP,
    "POST /talent/{talent_id}/unmerge": STEP,
    "DELETE /talent/{talent_id}": STEP,
    "DELETE /notes/{note_id}": STEP,
    "DELETE /pools/{pool_id}": STEP,
    "POST /imports": STEP,
    "POST /network/contact-requests": STEP,
    "POST /network/contact-requests/{request_id}/withdraw": STEP,
    "POST /exports": STEP,
    "GET /compliance/unknown": STEP,
    "GET /compliance/retention": STEP,
    "POST /compliance/re-permission": STEP,
    "GET /compliance/dsr": STEP,
    "POST /senders": STEP,
    "PATCH /senders/{sender_id}": STEP,
    "POST /off-limits": STEP,
    "DELETE /off-limits/{entry_id}": STEP,
    "GET /settings": STEP,
    "PATCH /settings": STEP,
    "PATCH /me/settings": STEP,
}
FILE = "Raw file bytes or a link to them: a tool never carries them."
BELL = "The bell of the page; Resana's own chat reads and marks a person's notices."
STAFF = "Only Resana's staff may do this."
HELP = "The help written into the pages; an assistant answers by itself."
IMPORTS = (
    "It needs the right to import people (`ahanroba.imports:write`), which Resana's agents do "
    "not hold; asked for in the access list. `open_person_step` gives the page."
)
NETWORK = (
    "It needs the right to contact people on the network (`ahanroba.network:write`), which "
    "Resana's agents do not hold; asked for in the access list. `search_talent` finds them."
)
DELETED = "Deleting is a person's step on the page."
VIEW = "A saved filter of a page; the list tools take the filters directly."
NO_TOOL = {
    "GET /exports/{export_id}": FILE,
    "GET /me": "The signed-in person; every call already carries who it is for.",
    "GET /notifications": BELL,
    "POST /notifications/read": BELL,
    "GET /ops/abuse-signals": STAFF,
    "POST /ops/orgs/{org_id}/outreach-suspension": STAFF,
    "DELETE /ops/orgs/{org_id}/outreach-suspension": STAFF,
    "POST /ai/assist": HELP,
    "POST /ai/classify": HELP,
    "GET /imports": IMPORTS,
    "GET /imports/{batch_id}": IMPORTS,
    "GET /imports/{batch_id}/errors": IMPORTS,
    "GET /imports/{batch_id}/events": IMPORTS,
    "PUT /imports/{batch_id}/mapping": IMPORTS,
    "POST /imports/{batch_id}/commit": IMPORTS,
    "POST /imports/{batch_id}/cancel": IMPORTS,
    "POST /imports/{batch_id}/revert": IMPORTS,
    "POST /imports/{batch_id}/files": FILE,
    "POST /imports/{batch_id}/files/{file_id}/complete": FILE,
    "DELETE /saved-searches/{saved_id}": DELETED,
    "DELETE /tags/{tag_id}": DELETED,
    "GET /network/profiles/{profile_id}": NETWORK,
    "GET /network/contact-requests": NETWORK,
    "GET /network/contact-requests/{request_id}": NETWORK,
    "GET /missions/{mission_id}/events": "The live progress of the page; `get_mission` answers with the same state.",
    "GET /senders/connections": "Mailboxes of the company with their addresses; a person picks one on the page.",
    "GET /senders/{sender_id}/health": "Part of `list_senders`.",
    "GET /views": VIEW,
    "POST /views": VIEW,
    "DELETE /views/{view_id}": VIEW,
}


def covered() -> dict[str, tuple[str, str]]:
    found: dict[str, tuple[str, str]] = {}
    for route, tool in OTHER_TOOLS.items():
        found[route] = (tool, CATALOG[tool][0])
    follow_up_tools = ("list_records", "list_tasks")
    found["POST /follow-ups/search"] = ("`, `".join(follow_up_tools), "read")
    for action in ACTIONS.values():
        names = [action.name, *([found[action.route][0]] if action.route in found else [])]
        found[action.route] = ("`, `".join(sorted(names)), action.kind)
    return found


def document(described: dict[str, str]) -> str:
    """``described``: each tool's description, as the MCP server lists it."""
    lines = [
        "# What an assistant can do in Ahanroba",
        "",
        "Written by `python scripts/agent_actions.py` from `apps/api/src/ahanroba_api/mcp`. A test "
        "compares it with the API's routes, so a new action needs a tool or a reason.",
        "",
        "Classes: `read` looks. `write` changes something inside the company. `outward` reaches "
        "another person or changes what they see, and waits for a person's yes in Resana. "
        "`critical` is a person's own decision: the tool only returns the page.",
        "",
        f"Tools: {len(described)}.",
        "",
        "## Tools",
        "",
        "| Tool | Class | What it does |",
        "| --- | --- | --- |",
    ]
    for name in sorted(described):
        first = " ".join(described[name].split()).split(". ")[0].rstrip(".").replace("|", "/")
        lines.append(f"| `{name}` | {CATALOG[name][0]} | {first}. |")
    lines += [
        "",
        "## Actions of the pages",
        "",
        "| Address | Tool | Class |",
        "| --- | --- | --- |",
    ]
    for route, (tool, kind) in sorted(covered().items(), key=lambda x: x[0].split(" ")[::-1]):
        lines.append(f"| `{route}` | `{tool}` | {kind} |")
    lines += ["", "## Without a tool", "", "| Address | Reason |", "| --- | --- |"]
    for route, reason in sorted(NO_TOOL.items(), key=lambda x: x[0].split(" ")[::-1]):
        lines.append(f"| `{route}` | {reason} |")
    return "\n".join(lines) + "\n"
