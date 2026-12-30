from typing import Annotated, Literal

from fastapi import APIRouter, Body, Query, Response, status
from sqlalchemy import select

from ahanroba_api.api.deps import (
    Idem,
    InboxWrite,
    Member,
    PoolsRead,
    PoolsWrite,
    TalentRead,
    TalentWrite,
)
from ahanroba_api.domain import texts
from ahanroba_api.domain.enums import RecordStatus, TaskKind
from ahanroba_api.domain.roles import Action
from ahanroba_api.http import AhanrobaRoute, IfMatch, etag_for
from ahanroba_api.models import Contactability, Task
from ahanroba_api.schemas.common import ContactabilityItem, Ok, TagCreate, TagOut, TalentSummary
from ahanroba_api.schemas.talent import (
    BulkIn,
    BulkOut,
    ContactsOut,
    EvidenceIn,
    InteractionIn,
    InteractionOut,
    KadrStatusOut,
    MergeIn,
    MergeOut,
    MergeSuggestionOut,
    NoteIn,
    NoteOut,
    NotePatch,
    ProvenanceOut,
    ResumeOut,
    StatusChangeOut,
    TalentCreate,
    TalentOut,
    TalentPatch,
    TimelineOut,
    UnmergeIn,
)
from ahanroba_api.schemas.work import (
    DirectMessageIn,
    DirectMessageOut,
    KadrJobList,
    KadrTransferIn,
    KadrTransferOut,
    TaskIn,
    TaskOut,
    TaskPatch,
    ViewIn,
    ViewOut,
)
from ahanroba_api.services import inbox as inbox_svc
from ahanroba_api.services import kadr as kadr_svc
from ahanroba_api.services import merges as merge_svc
from ahanroba_api.services import stages as stages_svc
from ahanroba_api.services import talent as talent_svc
from ahanroba_api.services import workspace
from ahanroba_api.services.core import audit, org_settings
from ahanroba_common.errors import Problem
from ahanroba_common.ids import new_id
from ahanroba_common.pagination import Page
from ahanroba_common.ratelimit import Limit, enforce

router = APIRouter(route_class=AhanrobaRoute, tags=["talent"])
BULK = Limit("bulk", 10, 60)
Limit_ = Annotated[int, Query(ge=1, le=100)]


@router.get("/talent")
async def list_talent(
    ctx: TalentRead,
    limit: Limit_ = 20,
    cursor: str | None = None,
    status_: Annotated[RecordStatus | None, Query(alias="status")] = None,
    q: Annotated[str | None, Query(max_length=200)] = None,
    tag_id: str | None = None,
    source: str | None = None,
    contactable: Literal["allowed", "one_to_one_only", "re_permission_only", "blocked"]
    | None = None,
    batch_id: str | None = None,
    activity: Literal["quiet", "active"] | None = None,
) -> Page[TalentSummary]:
    return await talent_svc.list_records(
        ctx,
        limit=limit,
        cursor=cursor,
        status=status_,
        q=q,
        tag_id=tag_id,
        source=source,
        contactable=contactable,
        batch_id=batch_id,
        activity=activity,
    )


@router.post("/talent", status_code=status.HTTP_201_CREATED, dependencies=[Idem])
async def create_talent(body: TalentCreate, ctx: TalentWrite, response: Response) -> TalentOut:
    out = await talent_svc.create_manual(ctx, body)
    response.headers["ETag"] = etag_for(out.version)
    response.headers["Location"] = f"/v1/talent/{out.id}"
    return out


@router.post("/talent/bulk", dependencies=[Idem])
async def bulk(body: BulkIn, ctx: TalentWrite) -> BulkOut:
    await enforce(ctx.services.redis, BULK, f"{ctx.org_id}:{ctx.user_id}")
    return await talent_svc.bulk(ctx, body)


@router.get("/talent/{talent_id}")
async def get_talent(talent_id: str, ctx: TalentRead, response: Response) -> TalentOut:
    out = await talent_svc.detail(ctx, talent_id)
    response.headers["ETag"] = etag_for(out.version)
    return out


@router.patch("/talent/{talent_id}")
async def patch_talent(
    talent_id: str,
    body: TalentPatch,
    ctx: TalentWrite,
    response: Response,
    if_match: IfMatch,
) -> TalentOut:
    out = await talent_svc.patch(ctx, talent_id, body, if_match)
    response.headers["ETag"] = etag_for(out.version)
    return out


@router.delete("/talent/{talent_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_talent(talent_id: str, ctx: TalentWrite) -> None:
    await talent_svc.delete_record(ctx, talent_id)


@router.get("/talent/{talent_id}/timeline")
async def timeline(
    talent_id: str, ctx: TalentRead, limit: Limit_ = 50, cursor: str | None = None
) -> Page[TimelineOut]:
    page = await talent_svc.timeline(ctx, talent_id, limit, cursor)
    return Page(
        items=[TimelineOut.model_validate(e) for e in page.items], next_cursor=page.next_cursor
    )


@router.get("/talent/{talent_id}/provenance")
async def provenance(
    talent_id: str, ctx: TalentRead, limit: Limit_ = 50, cursor: str | None = None
) -> Page[ProvenanceOut]:
    """Every piece of evidence for the record, newest first."""
    page = await talent_svc.provenance_page(ctx, talent_id, limit, cursor)
    return Page(
        items=[ProvenanceOut.model_validate(p) for p in page.items], next_cursor=page.next_cursor
    )


@router.post(
    "/talent/{talent_id}/provenance", status_code=status.HTTP_201_CREATED, dependencies=[Idem]
)
async def add_provenance(talent_id: str, body: EvidenceIn, ctx: TalentWrite) -> TalentOut:
    return await talent_svc.add_provenance(ctx, talent_id, body)


@router.get("/talent/{talent_id}/contactability")
async def contactability(talent_id: str, ctx: TalentRead) -> list[ContactabilityItem]:
    await talent_svc.load(ctx, talent_id)
    rows = await ctx.session.scalars(
        select(Contactability)
        .where(Contactability.talent_id == talent_id)
        .execution_options(populate_existing=True)
    )
    return [
        ContactabilityItem(
            channel=c.channel, state=c.state, reason=c.reason, computed_at=c.computed_at
        )
        for c in rows.all()
    ]


@router.get("/talent/{talent_id}/contacts")
async def contacts(talent_id: str, ctx: TalentRead) -> ContactsOut:
    return await talent_svc.reveal_contacts(ctx, talent_id)


@router.get("/talent/{talent_id}/resume")
async def resume(
    talent_id: str,
    ctx: TalentRead,
    format_: Annotated[Literal["url", "text"], Query(alias="format")] = "url",
) -> ResumeOut:
    return await talent_svc.resume(ctx, talent_id, format_)


@router.get("/talent/{talent_id}/notes")
async def notes(talent_id: str, ctx: TalentRead) -> list[NoteOut]:
    return await talent_svc.list_notes(ctx, talent_id)


@router.post("/talent/{talent_id}/notes", status_code=status.HTTP_201_CREATED, dependencies=[Idem])
async def add_note(talent_id: str, body: NoteIn, ctx: TalentWrite) -> NoteOut:
    return await talent_svc.add_note(ctx, talent_id, body)


@router.patch("/notes/{note_id}")
async def patch_note(note_id: str, body: NotePatch, ctx: TalentWrite) -> NoteOut:
    return await talent_svc.patch_note(ctx, note_id, body)


@router.delete("/notes/{note_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_note(note_id: str, ctx: TalentWrite) -> None:
    await talent_svc.delete_note(ctx, note_id)


@router.post(
    "/talent/{talent_id}/interactions", status_code=status.HTTP_201_CREATED, dependencies=[Idem]
)
async def interaction(talent_id: str, body: InteractionIn, ctx: TalentWrite) -> InteractionOut:
    return await talent_svc.log_interaction(ctx, talent_id, body)


@router.post("/talent/{talent_id}/do-not-contact", dependencies=[Idem])
async def do_not_contact(talent_id: str, ctx: TalentWrite) -> StatusChangeOut:
    return await talent_svc.set_status(ctx, talent_id, RecordStatus.DO_NOT_CONTACT)


@router.post("/talent/{talent_id}/archive", dependencies=[Idem])
async def archive(talent_id: str, ctx: TalentWrite) -> StatusChangeOut:
    return await talent_svc.set_status(ctx, talent_id, RecordStatus.ARCHIVED)


@router.post(
    "/talent/{talent_id}/messages", status_code=status.HTTP_201_CREATED, dependencies=[Idem]
)
async def direct_message(
    talent_id: str, body: DirectMessageIn, ctx: InboxWrite
) -> DirectMessageOut:
    return await inbox_svc.direct_message(ctx, talent_id, body)


@router.post("/talent/{talent_id}/send-to-kadr", dependencies=[Idem])
async def send_to_kadr(talent_id: str, ctx: TalentWrite) -> TaskOut:
    ctx.require(Action.SEND_TO_KADR)
    await talent_svc.load(ctx, talent_id)
    settings, _ = await org_settings(ctx.session, ctx.org_id)
    if not settings.kadr_enabled:
        raise Problem(
            409,
            "kadr-not-connected",
            detail="Connect Kadr in settings to move people into a hiring pipeline",
        )
    task = Task(
        id=new_id("task"),
        tenant_id=ctx.org_id,
        talent_id=talent_id,
        assignee_id=ctx.user_id,
        kind=str(TaskKind.SEND_TO_KADR),
        title=texts.text("task.kadr_pipeline", settings.locale),
        created_by=ctx.user_id,
    )
    ctx.session.add(task)
    audit(ctx.session, ctx.org_id, ctx.user_id, "kadr.transfer_requested", talent_id)
    await stages_svc.on_handed_off(ctx.session, ctx.org_id, talent_id, ctx.user_id)
    await ctx.session.flush()
    await ctx.session.refresh(task)
    return TaskOut(
        id=task.id,
        talent_id=talent_id,
        assignee_id=task.assignee_id,
        kind=task.kind,
        title=task.title,
        due_at=None,
        status=task.status,
        overdue=False,
        created_at=task.created_at,
        source_ref=None,
    )


@router.get("/kadr/jobs")
async def kadr_jobs(
    ctx: TalentRead,
    q: Annotated[
        str | None, Query(max_length=100, description="Words in the Kadr job title")
    ] = None,
    limit: Limit_ = 100,
    cursor: Annotated[
        str | None, Query(max_length=512, description="An empty cursor selects the first page.")
    ] = None,
) -> KadrJobList:
    settings, _ = await org_settings(ctx.session, ctx.org_id)
    return await kadr_svc.open_jobs(ctx, settings, q=q, limit=limit, cursor=cursor)


@router.post("/talent/{talent_id}/kadr-transfer", dependencies=[Idem])
async def kadr_transfer(talent_id: str, body: KadrTransferIn, ctx: TalentWrite) -> KadrTransferOut:
    settings, _ = await org_settings(ctx.session, ctx.org_id)
    result = await kadr_svc.transfer(ctx, settings, talent_id, body.job_id)
    return KadrTransferOut.model_validate(result)


@router.post("/talent/{talent_id}/kadr-status", dependencies=[Idem])
async def kadr_status(talent_id: str, ctx: TalentWrite) -> KadrStatusOut:
    """Ask Kadr now where a person sent to it stands."""
    settings, _ = await org_settings(ctx.session, ctx.org_id)
    out = talent_svc.kadr_status_out(await kadr_svc.check_now(ctx, settings, talent_id))
    if out is None:
        raise Problem(409, "invalid-state")
    return out


@router.get("/merge-suggestions")
async def merge_suggestions(
    ctx: TalentRead, limit: Limit_ = 20, cursor: str | None = None
) -> Page[MergeSuggestionOut]:
    return await merge_svc.suggestions(ctx, limit, cursor)


@router.post("/merge-suggestions/{suggestion_id}/dismiss", dependencies=[Idem])
async def dismiss(suggestion_id: str, ctx: TalentWrite) -> Ok:
    await merge_svc.dismiss(ctx, suggestion_id)
    return Ok()


@router.post("/talent/{talent_id}/merge", dependencies=[Idem])
async def merge(talent_id: str, body: MergeIn, ctx: TalentWrite) -> MergeOut:
    return await merge_svc.merge(ctx, talent_id, body)


@router.post("/talent/{talent_id}/unmerge", dependencies=[Idem])
async def unmerge(talent_id: str, body: UnmergeIn, ctx: TalentWrite) -> MergeOut:
    return await merge_svc.unmerge(ctx, talent_id, body.merge_id)


@router.get("/tags")
async def tags(ctx: PoolsRead) -> list[TagOut]:
    return await workspace.list_tags(ctx)


@router.post("/tags", status_code=status.HTTP_201_CREATED, dependencies=[Idem])
async def create_tag(body: TagCreate, ctx: PoolsWrite) -> TagOut:
    return await workspace.create_tag(ctx, body)


@router.delete("/tags/{tag_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_tag(tag_id: str, ctx: PoolsWrite) -> None:
    await workspace.delete_tag(ctx, tag_id)


@router.get("/views")
async def views(ctx: Member) -> list[ViewOut]:
    return await workspace.list_views(ctx)


@router.post("/views", status_code=status.HTTP_201_CREATED, dependencies=[Idem])
async def create_view(body: ViewIn, ctx: Member) -> ViewOut:
    return await workspace.create_view(ctx, body)


@router.delete("/views/{view_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_view(view_id: str, ctx: Member) -> None:
    await workspace.delete_view(ctx, view_id)


@router.post("/follow-ups/search")
async def search_follow_ups(
    ctx: TalentRead,
    queue: Annotated[Literal["late", "today", "renew", "blocked"], Body()],
    q: Annotated[str, Body(max_length=100)] = "",
    cursor: Annotated[str | None, Body(max_length=512)] = None,
    limit: Annotated[int, Body(strict=True, ge=1, le=100)] = 100,
) -> Page[TaskOut] | Page[TalentSummary]:
    """A private query over the signed-in member's tasks or permitted profiles."""
    ctx.require(Action.VIEW_RECORDS)
    if queue in {"late", "today"}:
        return await workspace.list_tasks(
            ctx,
            assignee="me",
            status="open",
            due="overdue" if queue == "late" else "today",
            q=q,
            cursor=cursor,
            limit=limit,
        )
    return await talent_svc.list_records(
        ctx,
        limit=limit,
        cursor=cursor,
        status=None,
        q=q,
        tag_id=None,
        source=None,
        contactable="blocked" if queue == "blocked" else "re_permission_only",
        batch_id=None,
    )


@router.get("/tasks")
async def tasks(
    ctx: Member,
    assignee: str | None = None,
    status_: Annotated[Literal["open", "done", "cancelled"] | None, Query(alias="status")] = None,
    due: Literal["overdue", "today"] | None = None,
    limit: Limit_ = 50,
    cursor: str | None = None,
) -> Page[TaskOut]:
    return await workspace.list_tasks(
        ctx, assignee=assignee, status=status_, due=due, limit=limit, cursor=cursor
    )


@router.post("/tasks", status_code=status.HTTP_201_CREATED, dependencies=[Idem])
async def create_task(body: TaskIn, ctx: PoolsWrite) -> TaskOut:
    return await workspace.create_task(ctx, body)


@router.patch("/tasks/{task_id}")
async def patch_task(task_id: str, body: TaskPatch, ctx: Member) -> TaskOut:
    return await workspace.patch_task(ctx, task_id, body)
