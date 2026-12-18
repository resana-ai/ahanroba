from collections.abc import Callable
from datetime import datetime
from typing import Annotated, Any, Literal

from mcp.server.mcpserver import Context, MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import Field

from ahanroba_api.campaigns import lifecycle
from ahanroba_api.campaigns import senders as senders_svc
from ahanroba_api.campaigns import service as campaigns
from ahanroba_api.container import Services
from ahanroba_api.domain.enums import PauseReason, PoolStage, PoolVisibility, RecordStatus
from ahanroba_api.domain.roles import Action
from ahanroba_api.mcp.catalog import CATALOG
from ahanroba_api.mcp.server import DEFAULT_LIMIT, READ, WRITE
from ahanroba_api.schemas.talent import NoteIn
from ahanroba_api.schemas.work import PoolIn, TaskIn, TaskPatch
from ahanroba_api.services import admin, compliance, inbox, kadr, missions, pools, talent, workspace
from ahanroba_api.services.core import audit, org_settings
from ahanroba_common.errors import Problem

REPLY_CLASS = Literal[
    "interested",
    "not_now",
    "not_interested",
    "unsubscribe",
    "auto_reply",
    "other",
    "needs_review",
]
CAMPAIGN_STATUS = Literal[
    "draft", "pending_approval", "running", "paused", "completed", "cancelled"
]


def _scope(tool: str) -> str:
    return CATALOG[tool][1]


def register(server: MCPServer, services: Callable[[], Services]) -> None:
    # Resolve the authorization and audit hooks per server, even on a second registration.
    from ahanroba_api.mcp.server import _ledger, tool_ctx

    @server.tool(
        name="list_pools",
        description=(
            "The talent pools the caller can see, with how many people each holds and how many "
            "sit in each engagement stage. add_to_pool and set_pool_stage take a pool id."
        ),
        annotations=READ,
    )
    async def list_pools(c: Context) -> dict[str, Any]:
        async with tool_ctx(services(), c, _scope("list_pools"), None, DEFAULT_LIMIT) as ctx:
            rows = await pools.list_pools(ctx)
            _ledger(ctx, "list_pools", None, results=len(rows))
            return {
                "items": [
                    {
                        "pool_id": p.id,
                        "name": p.name,
                        "description": p.description,
                        "visibility": p.visibility,
                        "mission_id": p.mission_id,
                        "members": p.member_count,
                        "by_stage": {str(stage): n for stage, n in p.stage_counts.items()},
                        "mine": p.owner_id == ctx.user_id,
                    }
                    for p in rows
                ]
            }

    @server.tool(
        name="list_pool_members",
        description=(
            "The people in one pool with their engagement stage, headline and whether they can "
            "be contacted; filter by stage. Never contact values."
        ),
        annotations=READ,
    )
    async def list_pool_members(
        pool_id: str,
        c: Context,
        stage: PoolStage | None = None,
        limit: Annotated[int, Field(ge=1, le=50)] = 25,
        cursor: str | None = None,
    ) -> dict[str, Any]:
        async with tool_ctx(services(), c, _scope("list_pool_members"), None, DEFAULT_LIMIT) as ctx:
            page = await pools.members(ctx, pool_id, limit, cursor, stage)
            _ledger(ctx, "list_pool_members", pool_id, results=len(page.items))
            return {
                "items": [
                    {
                        "talent_ref": m.talent_ref,
                        "source": m.source,
                        "stage": str(m.stage),
                        "stage_changed_at": m.stage_changed_at,
                        "added_at": m.added_at,
                        "note": m.note,
                        "display_name": m.talent.display_name if m.talent else None,
                        "headline": m.talent.headline
                        if m.talent
                        else (m.network or {}).get("headline"),
                        "city": (m.talent.city_label or m.talent.city) if m.talent else None,
                        "status": m.talent.status if m.talent else None,
                        "contactability": m.talent.contactability if m.talent else None,
                    }
                    for m in page.items
                ],
                "next_cursor": page.next_cursor,
            }

    @server.tool(
        name="list_missions",
        description=(
            "Sourcing missions with their status (draft, running, review, completed, "
            "cancelled, failed), progress and how many shortlist items wait for a decision."
        ),
        annotations=READ,
    )
    async def list_missions(
        c: Context,
        status: Annotated[str | None, Field(max_length=30)] = None,
        limit: Annotated[int, Field(ge=1, le=50)] = 20,
        cursor: str | None = None,
    ) -> dict[str, Any]:
        async with tool_ctx(
            services(), c, _scope("list_missions"), Action.MISSIONS, DEFAULT_LIMIT
        ) as ctx:
            page = await missions.list_missions(ctx, status, limit, cursor)
            _ledger(ctx, "list_missions", None, results=len(page.items))
            return {
                "items": [
                    {
                        "mission_id": m.id,
                        "title": m.title,
                        "status": m.status,
                        "status_reason": m.status_reason,
                        "target_count": m.target_count,
                        "progress": m.progress,
                        "shortlist": m.shortlist_counts,
                        "pool_id": m.pool_id,
                        "created_at": m.created_at,
                    }
                    for m in page.items
                ],
                "next_cursor": page.next_cursor,
            }

    @server.tool(
        name="get_mission",
        description=(
            "One sourcing mission: the brief with its must-haves, where it searches, its "
            "budget, how far it got and the pool its shortlist goes to."
        ),
        annotations=READ,
    )
    async def get_mission(mission_id: str, c: Context) -> dict[str, Any]:
        async with tool_ctx(
            services(), c, _scope("get_mission"), Action.MISSIONS, DEFAULT_LIMIT
        ) as ctx:
            out = await missions.to_out(ctx, await missions.load(ctx, mission_id))
            _ledger(ctx, "get_mission", mission_id)
            return {
                "mission_id": out.id,
                "title": out.title,
                "status": out.status,
                "status_reason": out.status_reason,
                "brief": out.brief,
                "must_have": out.must_have,
                "nice_to_have": out.nice_to_have,
                "sources": out.sources,
                "target_count": out.target_count,
                "budget": out.budget,
                "progress": out.progress,
                "shortlist": out.shortlist_counts,
                "pool_id": out.pool_id,
                "created_at": out.created_at,
                "completed_at": out.completed_at,
                "mission_url": f"{ctx.services.settings.public_url.rstrip('/')}/missions/{out.id}",
            }

    @server.tool(
        name="list_campaigns",
        description=(
            "Outreach campaigns with their goal (outreach, nurture, re_permission), status, "
            "audience size and whether they wait for an approval. Filter by q to match words "
            "in the campaign name or role title before paging. Keep the filters when following a cursor."
        ),
        annotations=READ,
    )
    async def list_campaigns(
        c: Context,
        status: CAMPAIGN_STATUS | None = None,
        goal: Literal["outreach", "nurture", "re_permission"] | None = None,
        limit: Annotated[int, Field(ge=1, le=50)] = 20,
        cursor: str | None = None,
        q: Annotated[str, Field(max_length=100)] = "",
    ) -> dict[str, Any]:
        async with tool_ctx(
            services(), c, _scope("list_campaigns"), Action.CAMPAIGNS, DEFAULT_LIMIT
        ) as ctx:
            page = await campaigns.list_campaigns(
                ctx, status, goal, limit, cursor, q=q, include_total=cursor is None
            )
            _ledger(ctx, "list_campaigns", None, results=len(page.items))
            return {
                "items": [
                    {
                        "campaign_id": x.id,
                        "name": x.name,
                        "goal": x.goal,
                        "role_title": x.role_title,
                        "status": x.status,
                        "pause_reason": x.pause_reason,
                        "steps": len(x.steps),
                        "audience": x.audience,
                        "waiting_for_approval": x.status == "pending_approval",
                        "mission_id": x.mission_id,
                        "launched_at": x.launched_at,
                        "completed_at": x.completed_at,
                    }
                    for x in page.items
                ],
                **({"total": page.total} if page.total is not None else {}),
                "next_cursor": page.next_cursor,
            }

    @server.tool(
        name="get_campaign_stats",
        description=(
            "How one campaign is doing: messages sent, delivered, opened and replied, per step "
            "and per channel, and how the replies were classified. Counts only."
        ),
        annotations=READ,
    )
    async def get_campaign_stats(campaign_id: str, c: Context) -> dict[str, Any]:
        async with tool_ctx(
            services(), c, _scope("get_campaign_stats"), Action.CAMPAIGNS, DEFAULT_LIMIT
        ) as ctx:
            out = await campaigns.stats(ctx, campaign_id)
            _ledger(ctx, "get_campaign_stats", campaign_id)
            return {"campaign_id": campaign_id, **out.model_dump(mode="json")}

    @server.tool(
        name="list_message_templates",
        description=(
            "The message templates campaigns are built from: kind, channel, language, the "
            "variables each fills in and whether it passed the compliance check."
        ),
        annotations=READ,
    )
    async def list_message_templates(c: Context) -> dict[str, Any]:
        async with tool_ctx(
            services(), c, _scope("list_message_templates"), Action.CAMPAIGNS, DEFAULT_LIMIT
        ) as ctx:
            rows = await senders_svc.list_templates(ctx)
            _ledger(ctx, "list_message_templates", None, results=len(rows))
            return {
                "items": [
                    {
                        "template_id": t.id,
                        "name": t.name,
                        "kind": t.kind,
                        "channel": t.channel,
                        "locale": t.locale,
                        "subject": t.subject,
                        "variables": t.variables,
                        "lint_status": t.lint_status,
                    }
                    for t in rows
                ]
            }

    @server.tool(
        name="list_replies",
        description=(
            "Replies to outreach, each with its class (interested, not_now, not_interested, "
            "unsubscribe, auto_reply, other), whether a person must check the class and whether "
            "it was handled. Pass handled=false for replies awaiting follow-up. The first page "
            "includes the filtered total. Open the inbox to read the message text."
        ),
        annotations=READ,
    )
    async def list_replies(
        c: Context,
        reply_class: REPLY_CLASS | None = None,
        campaign_id: str | None = None,
        limit: Annotated[int, Field(ge=1, le=50)] = 25,
        cursor: str | None = None,
        handled: bool | None = None,
    ) -> dict[str, Any]:
        async with tool_ctx(
            services(), c, _scope("list_replies"), Action.CAMPAIGNS, DEFAULT_LIMIT
        ) as ctx:
            page = await inbox.list_replies(
                ctx,
                klass=reply_class,
                campaign_id=campaign_id,
                assignee=None,
                limit=limit,
                cursor=cursor,
                handled=handled,
                include_total=cursor is None,
            )
            _ledger(ctx, "list_replies", campaign_id, results=len(page.items))
            return {
                "items": [
                    {
                        "reply_id": r.id,
                        "talent_id": r.talent_id,
                        "display_name": r.display_name,
                        "campaign_id": r.campaign_id,
                        "campaign_name": r.campaign_name,
                        "channel": r.channel,
                        "reply_class": r.human_override or r.reply_class,
                        "needs_review": r.needs_review,
                        "handled": r.handled,
                        "assignee_id": r.assignee_id,
                        "received_at": r.received_at,
                    }
                    for r in page.items
                ],
                **({"total": page.total} if page.total is not None else {}),
                "next_cursor": page.next_cursor,
            }

    @server.tool(
        name="list_tasks",
        description=(
            "Follow-up tasks: the caller's own by default, or everyone's with mine=false. "
            "Filter by status (open, done, cancelled) or due (overdue, today through the end of the day in Tehran). Search by task "
            "title or kind with q. Only people who can see names may search them. "
            "For blocked contacts and renewals use list_records with contactable."
        ),
        annotations=READ,
    )
    async def list_tasks(
        c: Context,
        status: Literal["open", "done", "cancelled"] | None = "open",
        due: Literal["overdue", "today"] | None = None,
        q: Annotated[str, Field(max_length=100)] = "",
        mine: bool = True,
        limit: Annotated[int, Field(ge=1, le=50)] = 25,
        cursor: str | None = None,
    ) -> dict[str, Any]:
        async with tool_ctx(services(), c, _scope("list_tasks"), None, DEFAULT_LIMIT) as ctx:
            page = await workspace.list_tasks(
                ctx,
                assignee=ctx.user_id if mine else None,
                status=status,
                due=due,
                q=q,
                limit=limit,
                cursor=cursor,
            )
            _ledger(ctx, "list_tasks", None, results=len(page.items))
            return {
                "items": [
                    {
                        "task_id": t.id,
                        "title": t.title,
                        "kind": t.kind,
                        "status": t.status,
                        "due_at": t.due_at,
                        "overdue": t.overdue,
                        "talent_id": t.talent_id,
                        "talent_name": t.talent_name,
                        "assignee_id": t.assignee_id,
                    }
                    for t in page.items
                ],
                "next_cursor": page.next_cursor,
            }

    @server.tool(
        name="list_saved_searches",
        description=(
            "The caller's saved searches with their query and filters; pass a query to "
            "search_talent to run it again."
        ),
        annotations=READ,
    )
    async def list_saved_searches(c: Context) -> dict[str, Any]:
        async with tool_ctx(
            services(), c, _scope("list_saved_searches"), Action.VIEW_RECORDS, DEFAULT_LIMIT
        ) as ctx:
            rows = await workspace.list_saved(ctx)
            _ledger(ctx, "list_saved_searches", None, results=len(rows))
            return {
                "items": [
                    {
                        "saved_search_id": s.id,
                        "name": s.name,
                        "query": s.query_text,
                        "filters": s.filters,
                        "scope": s.scope,
                        "alert": s.alert,
                        "last_alert_count": s.last_alert_count,
                    }
                    for s in rows
                ]
            }

    @server.tool(
        name="list_kadr_jobs",
        description=(
            "Find non-confidential open or paused jobs in Kadr by title. Pass q for "
            "title words and reuse next_cursor with the same filters until it is null. "
            "send_to_kadr takes one of these job ids."
        ),
        annotations=READ,
    )
    async def list_kadr_jobs(
        c: Context,
        q: Annotated[str | None, Field(max_length=100)] = None,
        limit: Annotated[int, Field(ge=1, le=50)] = 20,
        cursor: Annotated[str | None, Field(min_length=1, max_length=512)] = None,
    ) -> dict[str, Any]:
        async with tool_ctx(services(), c, _scope("list_kadr_jobs"), None, DEFAULT_LIMIT) as ctx:
            org, _ = await org_settings(ctx.session, ctx.org_id)
            page = await kadr.open_jobs(ctx, org, q=q, limit=limit, cursor=cursor)
            _ledger(ctx, "list_kadr_jobs", None, results=len(page.items))
            return {
                "items": [
                    {
                        "job_id": job.id,
                        "title": job.title,
                        "city": job.city,
                        "status": job.status,
                    }
                    for job in page.items
                ],
                "next_cursor": page.next_cursor,
            }

    @server.tool(
        name="get_sourcing_report",
        description=(
            "One of the sourcing reports over a period. kind: campaigns (reach and replies per "
            "campaign), sources (where records came from and how many can be contacted), team "
            "(activity per teammate), pools (size and movement per pool) or freshness (a "
            "snapshot, not a period: how old the resumes are, when people were last "
            "contacted, how complete records are and how many went quiet for 180 days, per "
            "pool and source). Aggregates only."
        ),
        annotations=READ,
    )
    async def get_sourcing_report(
        c: Context,
        kind: Literal["campaigns", "sources", "team", "pools", "freshness"] = "campaigns",
        date_from: datetime | None = None,
        date_to: datetime | None = None,
    ) -> dict[str, Any]:
        async with tool_ctx(
            services(), c, _scope("get_sourcing_report"), Action.REPORTS_AGGREGATE, DEFAULT_LIMIT
        ) as ctx:
            if date_from and date_to and date_to <= date_from:
                raise Problem(422, "validation-error", detail="date_to must be after date_from")
            out = await admin.report(ctx, kind, date_from, date_to)
            _ledger(ctx, "get_sourcing_report", None, kind=kind)
            return {"kind": kind, **out}

    @server.tool(
        name="get_compliance_summary",
        description=(
            "Where the talent bank stands on consent: how many records can be contacted and on "
            "what basis, how many are unknown or do-not-contact, and what is due for deletion. "
            "Counts only, for people who may see compliance."
        ),
        annotations=READ,
    )
    async def get_compliance_summary(c: Context) -> dict[str, Any]:
        async with tool_ctx(
            services(),
            c,
            _scope("get_compliance_summary"),
            Action.COMPLIANCE_READ,
            DEFAULT_LIMIT,
        ) as ctx:
            out = await compliance.summary(ctx)
            _ledger(ctx, "get_compliance_summary", None)
            return out

    @server.tool(
        name="get_usage",
        description=(
            "What the company used of its plan this month: records, searches, missions, "
            "messages and AI spend against the limits."
        ),
        annotations=READ,
    )
    async def get_usage(c: Context) -> dict[str, Any]:
        async with tool_ctx(services(), c, _scope("get_usage"), None, DEFAULT_LIMIT) as ctx:
            out = await admin.usage(ctx)
            _ledger(ctx, "get_usage", None)
            return out

    @server.tool(
        name="create_pool",
        description=(
            "Create a talent pool. visibility: private (the caller) or team. Nobody is added "
            "and nobody is contacted; add people with add_to_pool."
        ),
        annotations=WRITE,
    )
    async def create_pool(
        name: Annotated[str, Field(min_length=1, max_length=200)],
        c: Context,
        description: Annotated[str | None, Field(max_length=1000)] = None,
        visibility: PoolVisibility = PoolVisibility.PRIVATE,
    ) -> dict[str, Any]:
        async with tool_ctx(
            services(), c, _scope("create_pool"), Action.EDIT_RECORDS, DEFAULT_LIMIT
        ) as ctx:
            if not name.strip():
                raise Problem(422, "validation-error", detail="a pool needs a name")
            out = await pools.create(
                ctx, PoolIn(name=name.strip(), description=description, visibility=visibility)
            )
            _ledger(ctx, "create_pool", out.id)
            return {
                "pool_id": out.id,
                "name": out.name,
                "visibility": out.visibility,
                "pool_url": f"{ctx.services.settings.public_url.rstrip('/')}/pools/{out.id}",
            }

    @server.tool(
        name="add_note",
        description=(
            "Add a note to a person's record, for the team or private to the caller. Sends nothing."
        ),
        annotations=WRITE,
    )
    async def add_note(
        talent_id: str,
        body: Annotated[str, Field(min_length=1, max_length=5000)],
        c: Context,
        visibility: Literal["team", "private"] = "team",
    ) -> dict[str, Any]:
        async with tool_ctx(
            services(), c, _scope("add_note"), Action.EDIT_RECORDS, DEFAULT_LIMIT
        ) as ctx:
            out = await talent.add_note(ctx, talent_id, NoteIn(body=body, visibility=visibility))
            _ledger(ctx, "add_note", talent_id)
            return {"note_id": out.id, "talent_id": talent_id, "visibility": visibility}

    @server.tool(
        name="create_task",
        description=(
            "Create a follow-up task, for the caller or a teammate, about a person or on its "
            "own. kind: follow_up | call | reminder. Sends nothing."
        ),
        annotations=WRITE,
    )
    async def create_task(
        title: Annotated[str, Field(min_length=1, max_length=300)],
        c: Context,
        talent_id: str | None = None,
        kind: Literal["follow_up", "call", "reminder"] = "follow_up",
        due_at: datetime | None = None,
        assignee_id: str | None = None,
    ) -> dict[str, Any]:
        async with tool_ctx(
            services(), c, _scope("create_task"), Action.EDIT_RECORDS, DEFAULT_LIMIT
        ) as ctx:
            body = TaskIn.model_validate(
                {
                    "title": title,
                    "talent_id": talent_id,
                    "kind": kind,
                    "due_at": due_at,
                    "assignee_id": assignee_id,
                }
            )
            out = await workspace.create_task(ctx, body)
            _ledger(ctx, "create_task", out.id, kind=kind)
            return {
                "task_id": out.id,
                "status": out.status,
                "assignee_id": out.assignee_id,
                "due_at": out.due_at,
            }

    @server.tool(
        name="complete_task",
        description="Mark a follow-up task done: the caller's own, or anyone's for people who edit records.",
        annotations=WRITE,
    )
    async def complete_task(task_id: str, c: Context) -> dict[str, Any]:
        async with tool_ctx(services(), c, _scope("complete_task"), None, DEFAULT_LIMIT) as ctx:
            out = await workspace.patch_task(
                ctx, task_id, TaskPatch.model_validate({"status": "done"})
            )
            _ledger(ctx, "complete_task", task_id)
            return {"task_id": out.id, "status": out.status}

    @server.tool(
        name="mark_do_not_contact",
        description=(
            "Mark a person as do-not-contact, for example after they asked on a call: every "
            "campaign and direct message stops for them. A person lifts it in the web app."
        ),
        annotations=WRITE,
    )
    async def mark_do_not_contact(talent_id: str, c: Context) -> dict[str, Any]:
        async with tool_ctx(
            services(), c, _scope("mark_do_not_contact"), Action.EDIT_RECORDS, DEFAULT_LIMIT
        ) as ctx:
            out = await talent.set_status(ctx, talent_id, RecordStatus.DO_NOT_CONTACT)
            _ledger(ctx, "mark_do_not_contact", talent_id)
            return {"talent_id": out.id, "status": out.status, "contactability": out.contactability}

    @server.tool(
        name="pause_campaign",
        description=(
            "Pause a running campaign: nothing more is sent until a person resumes it in the "
            "web app. Messages already sent and their replies are untouched."
        ),
        annotations=WRITE,
    )
    async def pause_campaign(campaign_id: str, c: Context) -> dict[str, Any]:
        async with tool_ctx(
            services(), c, _scope("pause_campaign"), Action.CAMPAIGNS, DEFAULT_LIMIT
        ) as ctx:
            row = await campaigns.load(ctx, campaign_id, for_update=True)
            await lifecycle.pause(ctx.services, ctx.session, ctx.org_id, row, PauseReason.MANUAL)
            audit(ctx.session, ctx.org_id, ctx.user_id, "campaign.paused", campaign_id)
            out = await campaigns.to_out(ctx.session, row)
            _ledger(ctx, "pause_campaign", campaign_id, status=out.status)
            return {
                "campaign_id": out.id,
                "status": out.status,
                "pause_reason": out.pause_reason,
            }

    @server.tool(
        name="send_to_kadr",
        description=(
            "Hand a person from the talent bank to a job in Kadr, with the basis their data is "
            "held on: an application appears in that job's pipeline and nobody is messaged. "
            "Use a job id from list_kadr_jobs. Handing the same person to the same job twice "
            "returns the first application."
        ),
        annotations=WRITE,
    )
    async def send_to_kadr(
        talent_id: str,
        job_id: Annotated[str, Field(min_length=3, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")],
        c: Context,
    ) -> dict[str, Any]:
        async with tool_ctx(
            services(), c, _scope("send_to_kadr"), Action.EDIT_RECORDS, DEFAULT_LIMIT
        ) as ctx:
            org, _ = await org_settings(ctx.session, ctx.org_id)
            if not org.kadr_enabled:
                raise ToolError("kadr-not-connected: connect Kadr in settings first")
            result = await kadr.transfer(ctx, org, talent_id, job_id)
            _ledger(ctx, "send_to_kadr", talent_id, job_id=job_id)
            return {
                "talent_id": talent_id,
                "job_id": str(result.get("job_id") or job_id),
                "application_id": str(result["application_id"]),
                "duplicate": bool(result.get("duplicate")),
            }
