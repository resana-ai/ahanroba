from collections.abc import AsyncIterator, Callable, Mapping
from contextlib import asynccontextmanager
from dataclasses import replace
from datetime import datetime
from typing import Annotated, Any, Literal

from mcp.server.mcpserver import Context, MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.server.transport_security import TransportSecuritySettings
from mcp.types import ToolAnnotations
from pydantic import BaseModel, Field, ValidationError, model_validator
from pydantic.json_schema import SkipJsonSchema
from sqlalchemy import func, select

from ahanroba_api.campaigns import service as campaigns
from ahanroba_api.container import Services
from ahanroba_api.context import Ctx, resolve_role
from ahanroba_api.db import mark_actor, set_tenant
from ahanroba_api.domain import money
from ahanroba_api.domain.enums import PoolSource, PoolStage, SearchScope
from ahanroba_api.domain.roles import Action
from ahanroba_api.mcp import actions as page_actions
from ahanroba_api.mcp.catalog import ACTIONS, STEPS
from ahanroba_api.mcp.once import HEADER, Once, RedisKeep
from ahanroba_api.mcp.rows import Rows, RowsFrom
from ahanroba_api.models import Pool, TimelineEvent
from ahanroba_api.schemas.talent import InteractionIn, NextTask
from ahanroba_api.schemas.work import Budget, LaunchIn, MissionIn, PoolIn, SearchFilters, SearchIn
from ahanroba_api.services import captured, gateway, missions, pools, talent
from ahanroba_api.services import search as search_svc
from ahanroba_api.services.core import audit
from ahanroba_common.auth import Principal, principal_from_claims
from ahanroba_common.errors import Problem
from ahanroba_common.ratelimit import Limit, enforce
from ahanroba_common.spare import shared

SEARCH_LIMIT = Limit("mcp_search_talent", 30, 60)
MISSION_LIMIT = Limit("mcp_start_sourcing_mission", 10, 86400)
CAMPAIGN_LIMIT = Limit("mcp_start_campaign", 20, 86400)
DEFAULT_LIMIT = Limit("mcp_tools", 60, 60)
READ = ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=False)
WRITE = ToolAnnotations(
    readOnlyHint=False, destructiveHint=False, idempotentHint=False, openWorldHint=False
)
OUTWARD = ToolAnnotations(
    readOnlyHint=False, destructiveHint=False, idempotentHint=False, openWorldHint=True
)
INCLUDE = Literal["provenance", "contactability", "pools", "timeline"]


class ToolFilters(BaseModel):
    city: str | None = None
    remote_ok: bool | None = None
    min_years: int | None = Field(default=None, ge=0, le=50)
    skills: list[str] = Field(default_factory=list, max_length=20)
    industry: str | None = None
    pool_id: str | None = None
    contactable_only: bool = False


class NextTaskIn(BaseModel):
    kind: Literal["follow_up", "call", "reminder"] = "follow_up"
    due_at: datetime


class ExperienceIn(BaseModel):
    title: str | None = Field(default=None, max_length=200)
    company: str | None = Field(default=None, max_length=200)
    from_: str | None = Field(default=None, max_length=20, alias="from")
    to: str | None = Field(default=None, max_length=20)


class ProfileIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    headline: str | None = Field(default=None, max_length=300)
    location: str | None = Field(default=None, max_length=100)
    emails: list[str] = Field(default_factory=list, max_length=5)
    phones: list[str] = Field(default_factory=list, max_length=5)
    links: list[str] = Field(default_factory=list, max_length=20)
    skills: list[str] = Field(default_factory=list, max_length=50)
    summary: str | None = Field(default=None, max_length=4000)
    experience: list[ExperienceIn] = Field(default_factory=list, max_length=20)


class SourceIn(BaseModel):
    provider: str = Field(min_length=2, max_length=30, pattern=r"^[a-z0-9-]+$")
    url: str = Field(min_length=8, max_length=300, pattern=r"^https?://")


class MissionBudget(BaseModel):
    max_assessed: int | None = Field(default=None, ge=10, le=2000)
    max_ai_cost_toman: money.Toman | None = Field(
        default=None,
        description="The most the mission may spend on AI, in whole toman: "
        "200 thousand toman is 200000 (the default).",
    )
    max_ai_cost: SkipJsonSchema[int | None] = Field(default=None, ge=0, le=10**12)

    @model_validator(mode="after")
    def check_units(self) -> MissionBudget:
        if self.max_ai_cost_toman is not None and self.max_ai_cost is not None:
            raise ValueError("Send only max_ai_cost_toman for the mission budget")
        return self

    def rials(self) -> int | None:
        if self.max_ai_cost_toman is not None:
            return self.max_ai_cost_toman * money.RIALS
        return self.max_ai_cost


def _headers(c: Context) -> Mapping[str, str]:
    return c.headers or {}


async def _principal(services: Services, headers: Mapping[str, str], token: str) -> Principal:
    if gateway.from_shared_core(services.settings, token):
        return await gateway.federated_principal(services, token, headers.get("x-resana-org"))
    claims = await services.user_verifier.verify(token)
    return principal_from_claims(claims, token, headers.get("x-resana-org"))


class Server(MCPServer[Any]):
    """Each call goes through :class:`Once`; ``services`` is set by :func:`build_mcp`."""

    once = Once()
    services: Callable[[], Services]

    async def _caller(self, headers: Mapping[str, str]) -> str | None:
        """Who calls, from a verified token; None: the tool itself refuses the call."""
        authorization = headers.get("authorization", "")
        if not authorization.lower().startswith("bearer "):
            return None
        try:
            who = await _principal(self.services(), headers, authorization[7:].strip())
        except Problem:
            return None
        return f"{who.org_id}|{who.sub}"

    async def call_tool(
        self, name: str, arguments: dict[str, Any], context: Context[Any, Any] | None = None
    ) -> Any:
        async def run() -> Any:
            return await super(Server, self).call_tool(name, arguments, context)

        tool = self._tool_manager.get_tool(name)
        headers = {k.lower(): v for k, v in _headers(context).items()} if context else {}
        who = await self._caller(headers) if tool else None
        if who is None or tool is None:
            return await run()
        reads = bool(tool.annotations and tool.annotations.read_only_hint)
        return await self.once(
            RedisKeep(shared(self.services().redis)),
            run,
            who=who,
            tool=name,
            arguments=arguments,
            key=None if reads else headers.get(HEADER),
            output=tool.output_schema,
            approved=bool(not reads and tool.annotations and tool.annotations.open_world_hint),
        )


@asynccontextmanager
async def tool_ctx(
    services: Services, c: Context, scope: str, action: Action | None, rule: Limit
) -> AsyncIterator[Ctx]:
    headers = {k.lower(): v for k, v in _headers(c).items()}
    authorization = headers.get("authorization", "")
    if not authorization.lower().startswith("bearer "):
        raise ToolError("unauthenticated")
    try:
        principal = await _principal(services, headers, authorization[7:].strip())
        if principal.org_id is None:
            raise Problem(400, "org-required")
        role = await resolve_role(services, principal.sub, principal.org_id)
        if role is None:
            raise Problem(403, "forbidden")
        if scope not in principal.scopes:
            raise Problem(403, "insufficient-scope", required_scope=scope)
        await enforce(
            services.redis,
            rule,
            f"{principal.org_id}:{principal.sub}:{principal.client_id or 'user'}",
        )
        principal = replace(principal, role=role)
        async with services.sessionmaker() as session, session.begin():
            await set_tenant(session, principal.org_id)
            mark_actor(session, principal)
            ctx = Ctx(services, principal, session, headers.get("accept-language", "en")[:2])
            if action is not None:
                ctx.require(action)
            yield ctx
    except Problem as exc:
        raise ToolError(f"{exc.slug}: {exc.detail or exc.title or exc.slug}") from exc
    except ValidationError as exc:
        first = exc.errors()[0]
        where = ".".join(str(part) for part in first.get("loc", ())) or "arguments"
        raise ToolError(f"validation-error: {where}: {first.get('msg')}") from exc


def _ledger(ctx: Ctx, tool: str, target: str | None, **meta: Any) -> None:
    audit(
        ctx.session,
        ctx.org_id,
        ctx.user_id,
        f"mcp.{tool}",
        target,
        client_id=ctx.principal.client_id,
        **meta,
    )


def _search_filters(f: ToolFilters | None) -> SearchFilters:
    if f is None:
        return SearchFilters()
    return SearchFilters(
        locations=[f.city] if f.city else [],
        remote_ok=f.remote_ok,
        min_years=f.min_years,
        skills=list(f.skills),
        industries=[f.industry] if f.industry else [],
        pool_id=f.pool_id,
        contactable_only=f.contactable_only,
    )


def build_mcp(services: Callable[[], Services], app: Callable[[], Any] = lambda: None) -> MCPServer:
    server = Server(
        "ahanroba",
        title="Ahanroba",
        instructions=(
            "Sourcing and talent CRM tools. No tool returns contact values or the text of a "
            "reply, opens a network profile or sends a message outside start_campaign. Ids come "
            "from the list tools: list_pools, list_missions, list_campaigns, list_kadr_jobs. What "
            "only a person does has a page: open_person_step."
        ),
    )
    server.services = services

    @server.tool(
        name="search_records",
        description="Search sourcing missions this recruiter can open by title.",
        annotations=READ,
    )
    async def search_records(
        c: Context,
        q: Annotated[str, Field(min_length=2, max_length=80)],
        limit: Annotated[int, Field(ge=1, le=20)] = 6,
    ) -> dict[str, Any]:
        from sqlalchemy import func

        from ahanroba_api.models.work import SourcingMission
        from ahanroba_api.services.text_search import matches

        async with tool_ctx(
            services(), c, "ahanroba.missions:read", Action.MISSIONS, DEFAULT_LIMIT
        ) as ctx:
            stmt = select(SourcingMission).where(matches(q, SourcingMission.title))
            total = await ctx.session.scalar(select(func.count()).select_from(stmt.subquery()))
            rows = (
                await ctx.session.scalars(stmt.order_by(SourcingMission.id.desc()).limit(limit))
            ).all()
            _ledger(ctx, "search_records", None, results=len(rows))
            base = ctx.services.settings.public_url.rstrip("/")
            return {
                "total": int(total or 0),
                "items": [
                    {
                        "id": row.id,
                        "kind": "mission",
                        "title": row.title,
                        "note": "",
                        "url": f"{base}/missions/{row.id}",
                    }
                    for row in rows
                ],
            }

    @server.tool(
        name="search_talent",
        description="Natural-language search over the org talent bank and the discoverable Resana network",
        annotations=READ,
    )
    async def search_talent(
        query: Annotated[str, Field(min_length=1, max_length=500)],
        c: Context,
        scope: Literal["own", "network", "both"] = "own",
        filters: ToolFilters | None = None,
        limit: Annotated[int, Field(ge=1, le=25)] = 10,
        cursor: str | None = None,
    ) -> dict[str, Any]:
        async with tool_ctx(
            services(), c, "ahanroba.search:read", Action.VIEW_RECORDS, SEARCH_LIMIT
        ) as ctx:
            if cursor:
                search_id, _, inner = cursor.partition(".")
                out = await search_svc.page(ctx, search_id, inner or None)
            else:
                out, _ = await search_svc.search(
                    ctx,
                    SearchIn(
                        query=query,
                        scope=SearchScope(scope),
                        filters=_search_filters(filters),
                        limit=limit,
                    ),
                )
            items: list[dict[str, Any]] = [
                {
                    "talent_ref": own.id,
                    "source": "own",
                    "display_name": own.display_name,
                    "headline": own.headline,
                    "city": own.city_label or own.city,
                    "experience_years": own.experience_years,
                    "freshness": own.resume_age,
                    "contactability": own.contactability,
                    "reasons": [r.text for r in own.reasons],
                }
                for own in (out.own.items if out.own else [])
            ]
            items.extend(
                {
                    "talent_ref": net.network_ref,
                    "source": "network",
                    "display_name": None,
                    "headline": net.headline,
                    "city": net.city,
                    "experience_years": net.experience_years,
                    "freshness": None,
                    "contactability": net.contactability,
                    "reasons": [],
                }
                for net in (out.network.items if out.network else [])
            )
            _ledger(ctx, "search_talent", out.search_id, scope=scope, results=len(items))
            return {
                "parsed_filters": out.parsed_filters,
                "items": items,
                "next_cursor": f"{out.search_id}.{out.next_cursor}" if out.next_cursor else None,
                "degraded": out.degraded,
            }

    @server.tool(
        name="add_to_pool",
        description="Add own records or network references to a pool; never contacts anyone",
        annotations=WRITE,
    )
    async def add_to_pool(
        talent_refs: Annotated[list[str], Field(min_length=1, max_length=100)],
        c: Context,
        pool_id: str | None = None,
        pool_name: Annotated[str | None, Field(max_length=200)] = None,
        note: Annotated[str | None, Field(max_length=500)] = None,
    ) -> dict[str, Any]:
        if not pool_id and not pool_name:
            raise ToolError("validation-error: pool_id or pool_name is required")
        async with tool_ctx(
            services(), c, "ahanroba.pools:write", Action.EDIT_RECORDS, DEFAULT_LIMIT
        ) as ctx:
            target = pool_id
            if target is None:
                existing = await ctx.session.scalar(
                    select(Pool.id).where(Pool.name == pool_name, Pool.owner_id == ctx.user_id)
                )
                target = existing or (await pools.create(ctx, PoolIn(name=pool_name or ""))).id
            result = await pools.add_members(ctx, target, talent_refs, note, source=PoolSource.MCP)
            _ledger(ctx, "add_to_pool", target, added=len(result.added))
            return {"pool_id": target, "added": result.added, "skipped": result.skipped}

    @server.tool(
        name="import_talent",
        description=(
            "Keep a profile the Resana browser overlay read on a site (LinkedIn, X, GitHub, Quera, a "
            "job board) as a talent record: the person, where it was read (source provider and "
            "url) and optionally the pool to put them in. The same page, the same personal "
            "profile among the links, or the same email or phone never makes a second record; "
            "the existing one is returned with created false. "
            "A new record starts with an unknown lawful basis and a review task; nobody is "
            "contacted. Returns the record id and its address in Ahanroba, never contact values."
        ),
        annotations=WRITE,
    )
    async def import_talent(
        profile: ProfileIn,
        source: SourceIn,
        c: Context,
        pool_id: str | None = None,
    ) -> dict[str, Any]:
        async with tool_ctx(
            services(), c, "ahanroba.talent:write", Action.EDIT_RECORDS, DEFAULT_LIMIT
        ) as ctx:
            kept = await captured.capture(
                ctx,
                name=profile.name,
                headline=profile.headline,
                location=profile.location,
                emails=list(profile.emails),
                phones=list(profile.phones),
                links=list(profile.links),
                skills=list(profile.skills),
                summary=profile.summary,
                experience=[e.model_dump(by_alias=True) for e in profile.experience],
                provider=source.provider,
                url=source.url,
                pool_id=pool_id,
            )
            _ledger(
                ctx,
                "import_talent",
                kept.talent_id,
                provider=source.provider,
                created=kept.created,
            )
            out: dict[str, Any] = {
                "talent_id": kept.talent_id,
                "created": kept.created,
                "url": f"{ctx.services.settings.public_url.rstrip('/')}/talent/{kept.talent_id}",
                "matched_on": kept.matched_on,
            }
            if pool_id:
                out["pool"] = {"pool_id": pool_id, "added": kept.pool_added}
            if kept.github:
                out["github"] = kept.github
            return out

    @server.tool(
        name="set_pool_stage",
        description=(
            "Move pool members to an engagement stage, for example after a call; "
            "never contacts anyone"
        ),
        annotations=WRITE,
    )
    async def set_pool_stage(
        pool_id: str,
        talent_refs: Annotated[list[str], Field(min_length=1, max_length=100)],
        stage: PoolStage,
        c: Context,
    ) -> dict[str, Any]:
        async with tool_ctx(
            services(), c, "ahanroba.pools:write", Action.EDIT_RECORDS, DEFAULT_LIMIT
        ) as ctx:
            result = await pools.move(ctx, pool_id, talent_refs, stage)
            _ledger(ctx, "set_pool_stage", pool_id, stage=str(stage), moved=len(result.moved))
            return {"pool_id": pool_id, "moved": result.moved, "skipped": result.skipped}

    @server.tool(
        name="start_sourcing_mission",
        description="Start a sourcing mission; it only searches and drafts, never sends. A budget is in whole toman; the answer repeats it in words",
        annotations=WRITE,
    )
    async def start_sourcing_mission(
        brief: Annotated[str, Field(min_length=10, max_length=4000)],
        c: Context,
        sources: Annotated[list[Literal["own", "network"]], Field(min_length=1)],
        must_have: Annotated[list[str] | None, Field(max_length=15)] = None,
        nice_to_have: Annotated[list[str] | None, Field(max_length=15)] = None,
        target_count: Annotated[int, Field(ge=10, le=100)] = 25,
        off_limits: Annotated[list[str] | None, Field(max_length=50)] = None,
        budget: MissionBudget | None = None,
    ) -> dict[str, Any]:
        async with tool_ctx(
            services(), c, "ahanroba.missions:write", Action.MISSIONS, MISSION_LIMIT
        ) as ctx:
            base = Budget()
            wanted = budget.rials() if budget else None
            if wanted is not None:
                try:
                    money.ensure_plausible(
                        wanted // money.RIALS, "mission", {"mission": money.MISSION_TOMAN}
                    )
                except money.ImplausiblePayError as exc:
                    raise ToolError(f"validation-error: {exc}") from exc
            body = MissionIn(
                brief=brief,
                must_have=must_have or [],
                nice_to_have=nice_to_have or [],
                target_count=target_count,
                sources=list(sources),
                off_limits=off_limits or [],
                budget=Budget(
                    max_assessed=(
                        budget.max_assessed if budget and budget.max_assessed else base.max_assessed
                    ),
                    max_ai_cost=base.max_ai_cost if wanted is None else wanted,
                ),
            )
            out = await missions.create(ctx, body)
            _ledger(ctx, "start_sourcing_mission", out.id)
            return {
                "mission_id": out.id,
                "status": out.status,
                "brief_preview": out.brief_preview,
                "budget_in_words": money.amount_in_words(
                    body.budget.max_ai_cost // money.RIALS, "mission"
                ),
                "mission_url": f"{ctx.services.settings.public_url.rstrip('/')}/missions/{out.id}",
            }

    @server.tool(
        name="start_campaign",
        description="Submit a prepared campaign; first contact always waits for human approval",
        annotations=OUTWARD,
    )
    async def start_campaign(
        c: Context,
        campaign_id: str | None = None,
        mission_id: str | None = None,
        note_for_approver: Annotated[str | None, Field(max_length=200)] = None,
    ) -> dict[str, Any]:
        if bool(campaign_id) == bool(mission_id):
            raise ToolError("validation-error: pass exactly one of campaign_id or mission_id")
        async with tool_ctx(
            services(), c, "ahanroba.campaigns:write", Action.CAMPAIGNS, CAMPAIGN_LIMIT
        ) as ctx:
            target = campaign_id or (await missions.campaign_from(ctx, mission_id or "")).id
            out = await campaigns.launch(ctx, target, LaunchIn(note_for_approver=note_for_approver))
            _ledger(ctx, "start_campaign", target, status=out.status)
            result: dict[str, Any] = {
                "status": out.status,
                "campaign_id": out.campaign_id,
                "audience": {"included": out.audience.included, "excluded": out.audience.excluded},
            }
            if out.approval_id:
                result["approval_id"] = out.approval_id
            return result

    @server.tool(
        name="get_talent",
        description="One record with provenance, contactability, pools and a short timeline; never contact values",
        annotations=READ,
    )
    async def get_talent(
        talent_id: str,
        c: Context,
        include: list[INCLUDE] | None = None,
        rows_from: RowsFrom = 1,
    ) -> dict[str, Any]:
        async with tool_ctx(services(), c, "ahanroba.talent:read", None, DEFAULT_LIMIT) as ctx:
            out = await talent.detail(ctx, talent_id)
            wanted = set(include or [])
            result: dict[str, Any] = {
                "talent_id": out.id,
                "display_name": out.display_name,
                "headline": out.headline,
                "city": out.city_label or out.city,
                "experience_years": out.experience_years,
                "skills": out.skills,
                "status": out.status,
                "freshness": out.resume_age,
                "freshness_warning": out.freshness_warning,
                "last_interaction_at": out.last_interaction_at,
            }
            if "provenance" in wanted:
                result["provenance"] = [
                    p.model_dump(mode="json", exclude={"evidence_ref"}) for p in out.provenance
                ]
            if "contactability" in wanted:
                result["contactability"] = out.contactability_detail and [
                    {"channel": d.channel, "state": d.state, "reason": d.reason}
                    for d in out.contactability_detail
                ]
            if "pools" in wanted:
                result["pools"] = [p.model_dump() for p in out.pools]
            if out.kadr is not None:
                result["kadr"] = out.kadr.model_dump(mode="json")
            if "timeline" in wanted:
                stmt = talent.visible_timeline(ctx, talent_id)
                total = (
                    await ctx.session.scalar(select(func.count()).select_from(stmt.subquery())) or 0
                )
                view = Rows(rows_from, 20)
                rows = (
                    await ctx.session.scalars(
                        stmt.order_by(TimelineEvent.at.desc(), TimelineEvent.id.desc())
                        .offset(min(rows_from - 1, total))
                        .limit(view.most)
                    )
                ).all()
                result["timeline"] = [
                    {"kind": e.kind, "summary": e.summary, "at": e.at.isoformat()} for e in rows
                ]
                view.page("timeline", len(rows), total)
                result |= view.told()
            _ledger(ctx, "get_talent", talent_id)
            return result

    @server.tool(
        name="get_mission_shortlist",
        description="Shortlist of a mission with reasons, evidence, gaps and draft message",
        annotations=READ,
    )
    async def get_mission_shortlist(
        mission_id: str,
        c: Context,
        decision: Literal["pending", "approved", "edited", "discarded"] | None = None,
        limit: Annotated[int, Field(ge=1, le=50)] = 25,
        cursor: str | None = None,
    ) -> dict[str, Any]:
        async with tool_ctx(
            services(), c, "ahanroba.missions:read", Action.MISSIONS, DEFAULT_LIMIT
        ) as ctx:
            mission = await missions.load(ctx, mission_id)
            page = await missions.shortlist(ctx, mission_id, decision, limit, cursor)
            _ledger(ctx, "get_mission_shortlist", mission_id)
            return {
                "status": mission.status,
                "items": [
                    {
                        "item_id": i.id,
                        "talent_ref": i.talent_ref,
                        "rank": i.rank,
                        "reasons": i.reasons,
                        "gaps": i.gaps,
                        "evidence": i.evidence,
                        "contactability": i.contactability,
                        "draft_message": i.edited_message or i.draft_message,
                        "decision": i.decision,
                    }
                    for i in page.items
                ],
                "next_cursor": page.next_cursor,
            }

    @server.tool(
        name="log_interaction",
        description="Log a call, meeting or note on the timeline and create a follow-up task; sends nothing",
        annotations=WRITE,
    )
    async def log_interaction(
        talent_id: str,
        kind: Literal["call", "meeting", "note"],
        occurred_at: datetime,
        summary: Annotated[str, Field(min_length=1, max_length=1000)],
        c: Context,
        next_task: NextTaskIn | None = None,
    ) -> dict[str, Any]:
        async with tool_ctx(
            services(), c, "ahanroba.talent:write", Action.EDIT_RECORDS, DEFAULT_LIMIT
        ) as ctx:
            body = InteractionIn(
                kind=kind,
                occurred_at=occurred_at,
                summary=summary,
                next_task=NextTask.model_validate(
                    {"kind": next_task.kind, "due_at": next_task.due_at}
                )
                if next_task
                else None,
            )
            out = await talent.log_interaction(ctx, talent_id, body)
            _ledger(ctx, "log_interaction", talent_id, kind=kind)
            return out.model_dump(mode="json")

    from ahanroba_api.mcp.workspace import register as register_workspace

    register_workspace(server, services)
    for item in ACTIONS.values():
        page_actions.register(server, services, app, item)

    @server.tool(
        name="open_person_step",
        description=(
            "Get the page where a person does what no assistant may: "
            + ", ".join(STEPS)
            + ". Nothing is changed. record_id is the id of the mission, campaign, record or "
            "pool, where the step is about one."
        ),
        annotations=READ,
    )
    async def open_person_step(
        step: str, c: Context, record_id: str | None = None
    ) -> dict[str, Any]:
        return await page_actions.person_step(services(), app(), c, step, record_id)

    return server


def transport_security(hosts: list[str]) -> TransportSecuritySettings:
    if not hosts:
        return TransportSecuritySettings(enable_dns_rebinding_protection=False)
    return TransportSecuritySettings(
        enable_dns_rebinding_protection=True, allowed_hosts=hosts, allowed_origins=[]
    )
