from datetime import timedelta

from sqlalchemy import ColumnElement, and_, delete, func, or_, select, update

from ahanroba_api.context import Ctx
from ahanroba_api.db import one_at_a_time
from ahanroba_api.domain.enums import AlertCadence, TaskStatus
from ahanroba_api.domain.org_settings import hidden_in_app
from ahanroba_api.domain.records import company_key, preferred_name
from ahanroba_api.domain.roles import Action
from ahanroba_api.domain.schedule import TEHRAN
from ahanroba_api.domain.texts import notification_text
from ahanroba_api.models import (
    Notification,
    OffLimitsEntry,
    SavedSearch,
    SavedView,
    Tag,
    TalentRecord,
    TalentTag,
    Task,
)
from ahanroba_api.schemas.common import TagCreate, TagOut
from ahanroba_api.schemas.work import (
    NotificationOut,
    OffLimitsIn,
    OffLimitsOut,
    SavedSearchIn,
    SavedSearchOut,
    SavedSearchPatch,
    TaskIn,
    TaskOut,
    TaskPatch,
    ViewIn,
    ViewOut,
)
from ahanroba_api.services.core import (
    audit,
    emit_index,
    entitlement,
    now,
    require_member,
    user_settings,
)
from ahanroba_api.services.talent import visible_people
from ahanroba_api.services.text_search import matches
from ahanroba_common.errors import Problem
from ahanroba_common.ids import new_id
from ahanroba_common.pagination import Page, decode_time_cursor, encode_cursor
from ahanroba_common.sensitive import sensitive_filter_keys


async def list_tags(ctx: Ctx) -> list[TagOut]:
    return [
        TagOut.model_validate(t)
        for t in (await ctx.session.scalars(select(Tag).order_by(Tag.name))).all()
    ]


async def create_tag(ctx: Ctx, body: TagCreate) -> TagOut:
    ctx.require(Action.EDIT_RECORDS)
    existing = await ctx.session.scalar(select(Tag).where(Tag.name == body.name.strip()))
    if existing:
        return TagOut.model_validate(existing)
    tag = Tag(id=new_id("tag"), tenant_id=ctx.org_id, name=body.name.strip(), color=body.color)
    ctx.session.add(tag)
    await ctx.session.flush()
    return TagOut.model_validate(tag)


async def delete_tag(ctx: Ctx, tag_id: str) -> None:
    ctx.require(Action.DELETE_TAGS)
    tag = await ctx.session.get(Tag, tag_id)
    if tag is None:
        raise Problem(404, "not-found")
    talent_ids = list(
        (
            await ctx.session.scalars(select(TalentTag.talent_id).where(TalentTag.tag_id == tag_id))
        ).all()
    )
    await ctx.session.delete(tag)
    emit_index(ctx.session, ctx.org_id, talent_ids)
    audit(ctx.session, ctx.org_id, ctx.user_id, "tag.deleted", tag_id, affected=len(talent_ids))


async def list_views(ctx: Ctx) -> list[ViewOut]:
    rows = await ctx.session.scalars(
        select(SavedView)
        .where(or_(SavedView.owner_id == ctx.user_id, SavedView.shared.is_(True)))
        .order_by(SavedView.created_at)
    )
    return [ViewOut.model_validate(v) for v in rows.all()]


async def create_view(ctx: Ctx, body: ViewIn) -> ViewOut:
    view = SavedView(
        id=new_id("view"), tenant_id=ctx.org_id, owner_id=ctx.user_id, **body.model_dump()
    )
    ctx.session.add(view)
    await ctx.session.flush()
    await ctx.session.refresh(view)
    return ViewOut.model_validate(view)


async def delete_view(ctx: Ctx, view_id: str) -> None:
    view = await ctx.session.get(SavedView, view_id)
    if view is None or view.owner_id != ctx.user_id:
        raise Problem(404, "not-found")
    await ctx.session.delete(view)


def _visible_assignment(ctx: Ctx) -> ColumnElement[bool]:
    return and_(
        Task.assignee_id == ctx.user_id,
        or_(Task.talent_id.is_(None), Task.talent_id.in_(visible_people(ctx))),
    )


def _task_out(task: Task, name: str | None, *, restricted: bool = False) -> TaskOut:
    return TaskOut(
        id=task.id,
        talent_id=task.talent_id,
        talent_name=None if restricted else name,
        assignee_id=task.assignee_id,
        kind=task.kind,
        title=task.title,
        due_at=task.due_at,
        status=task.status,
        overdue=bool(task.due_at and task.status == TaskStatus.OPEN and task.due_at < now()),
        created_at=task.created_at,
        source_ref=None if restricted else task.source_ref,
    )


async def list_tasks(
    ctx: Ctx,
    *,
    assignee: str | None,
    status: str | None,
    due: str | None,
    limit: int,
    cursor: str | None,
    q: str = "",
) -> Page[TaskOut]:
    stmt = select(Task, TalentRecord.name_fa, TalentRecord.name_en).outerjoin(
        TalentRecord, TalentRecord.id == Task.talent_id
    )
    restricted = not ctx.can(Action.VIEW_RECORDS)
    if restricted:
        stmt = stmt.where(_visible_assignment(ctx))
    if assignee:
        stmt = stmt.where(Task.assignee_id == (ctx.user_id if assignee == "me" else assignee))
    if q.strip():
        stmt = stmt.where(
            matches(q, Task.title, Task.kind)
            if restricted
            else matches(q, Task.title, Task.kind, TalentRecord.name_fa, TalentRecord.name_en)
        )
    stmt = stmt.where(Task.status == (status or TaskStatus.OPEN))
    current = now()
    if due == "overdue":
        stmt = stmt.where(Task.due_at < current)
    elif due == "today":
        tomorrow = (current.astimezone(TEHRAN) + timedelta(days=1)).replace(
            hour=0,
            minute=0,
            second=0,
            microsecond=0,
        )
        stmt = stmt.where(Task.due_at < tomorrow)
    if cursor:
        ts, rid = decode_time_cursor(cursor)
        stmt = stmt.where(or_(Task.created_at < ts, and_(Task.created_at == ts, Task.id < rid)))
    rows = (
        await ctx.session.execute(
            stmt.order_by(Task.created_at.desc(), Task.id.desc()).limit(limit + 1)
        )
    ).all()
    items = [
        _task_out(t, preferred_name(fa, en, ctx.lang), restricted=restricted)
        for t, fa, en in rows[:limit]
    ]
    nxt = (
        encode_cursor(rows[limit - 1][0].created_at, rows[limit - 1][0].id)
        if len(rows) > limit
        else None
    )
    return Page(items=items, next_cursor=nxt)


async def create_task(ctx: Ctx, body: TaskIn) -> TaskOut:
    ctx.require(Action.EDIT_RECORDS)
    if body.talent_id is not None and await ctx.session.get(TalentRecord, body.talent_id) is None:
        raise Problem(404, "not-found", detail="talent not found")
    if body.assignee_id is not None:
        await require_member(ctx.services, ctx.org_id, body.assignee_id)
    task = Task(
        id=new_id("task"),
        tenant_id=ctx.org_id,
        talent_id=body.talent_id,
        assignee_id=body.assignee_id or ctx.user_id,
        kind=str(body.kind),
        title=body.title,
        due_at=body.due_at,
        created_by=ctx.user_id,
    )
    ctx.session.add(task)
    await ctx.session.flush()
    await ctx.session.refresh(task)
    return _task_out(task, None)


async def patch_task(ctx: Ctx, task_id: str, body: TaskPatch) -> TaskOut:
    stmt = select(Task).where(Task.id == task_id)
    if not ctx.can(Action.EDIT_RECORDS):
        stmt = stmt.where(_visible_assignment(ctx))
    task = await ctx.session.scalar(stmt.with_for_update())
    if task is None:
        raise Problem(404, "not-found")
    data = body.model_dump(exclude_unset=True)
    if "assignee_id" in data:
        ctx.require(Action.EDIT_RECORDS)
        await require_member(ctx.services, ctx.org_id, data["assignee_id"])
    for key, value in data.items():
        setattr(task, key, str(value) if key == "status" else value)
    if "due_at" in data:
        task.reminded_at = None
    if data.get("status") == TaskStatus.DONE:
        task.completed_at = now()
    await ctx.session.flush()
    return _task_out(task, None, restricted=not ctx.can(Action.VIEW_RECORDS))


async def list_saved(ctx: Ctx) -> list[SavedSearchOut]:
    rows = await ctx.session.scalars(
        select(SavedSearch)
        .where(SavedSearch.owner_id == ctx.user_id)
        .order_by(SavedSearch.created_at.desc())
    )
    return [SavedSearchOut.model_validate(s) for s in rows.all()]


async def _check_alert_quota(ctx: Ctx, alert: AlertCadence) -> None:
    if alert == AlertCadence.NONE:
        return
    await one_at_a_time(ctx.session, f"ahanroba-alerts:{ctx.org_id}")
    limit = await entitlement(ctx.services, ctx.org_id, "ahanroba:saved_search_alerts")
    active = await ctx.session.scalar(
        select(func.count())
        .select_from(SavedSearch)
        .where(SavedSearch.tenant_id == ctx.org_id, SavedSearch.alert != AlertCadence.NONE)
    )
    if (active or 0) >= limit:
        raise Problem(
            402,
            "quota-exceeded",
            detail=f"At most {limit} saved searches with alerts per workspace",
            limit=limit,
        )


async def create_saved(ctx: Ctx, body: SavedSearchIn) -> SavedSearchOut:
    if bad := sensitive_filter_keys(body.filters):
        raise Problem(422, "sensitive-filter-rejected", rejected=bad)
    await _check_alert_quota(ctx, body.alert)
    row = SavedSearch(
        id=new_id("ss"), tenant_id=ctx.org_id, owner_id=ctx.user_id, **body.model_dump(mode="json")
    )
    row.last_alert_at = now()
    ctx.session.add(row)
    await ctx.session.flush()
    await ctx.session.refresh(row)
    return SavedSearchOut.model_validate(row)


async def patch_saved(ctx: Ctx, saved_id: str, body: SavedSearchPatch) -> SavedSearchOut:
    row = await ctx.session.get(SavedSearch, saved_id, with_for_update=True)
    if row is None or row.owner_id != ctx.user_id:
        raise Problem(404, "not-found")
    data = body.model_dump(exclude_unset=True, mode="json")
    if data.get("filters") and (bad := sensitive_filter_keys(data["filters"])):
        raise Problem(422, "sensitive-filter-rejected", rejected=bad)
    if data.get("alert") and row.alert == AlertCadence.NONE:
        await _check_alert_quota(ctx, AlertCadence(data["alert"]))
    for key, value in data.items():
        setattr(row, key, value)
    await ctx.session.flush()
    return SavedSearchOut.model_validate(row)


async def delete_saved(ctx: Ctx, saved_id: str) -> None:
    row = await ctx.session.get(SavedSearch, saved_id)
    if row is None or row.owner_id != ctx.user_id:
        raise Problem(404, "not-found")
    await ctx.session.delete(row)


async def list_off_limits(ctx: Ctx) -> list[OffLimitsOut]:
    rows = await ctx.session.scalars(select(OffLimitsEntry).order_by(OffLimitsEntry.company_name))
    return [OffLimitsOut.model_validate(r) for r in rows.all()]


async def create_off_limits(ctx: Ctx, body: OffLimitsIn) -> OffLimitsOut:
    ctx.require(Action.COMPLIANCE_WRITE)
    row = OffLimitsEntry(
        id=new_id("olt"),
        tenant_id=ctx.org_id,
        company_name=body.company_name.strip(),
        company_key=company_key(body.company_name),
        reason=body.reason,
        until=body.until,
        created_by=ctx.user_id,
    )
    ctx.session.add(row)
    audit(ctx.session, ctx.org_id, ctx.user_id, "off_limits.added", row.id)
    await ctx.session.flush()
    await ctx.session.refresh(row)
    return OffLimitsOut.model_validate(row)


async def delete_off_limits(ctx: Ctx, entry_id: str) -> None:
    ctx.require(Action.COMPLIANCE_WRITE)
    result = await ctx.session.execute(delete(OffLimitsEntry).where(OffLimitsEntry.id == entry_id))
    if not getattr(result, "rowcount", 0):
        raise Problem(404, "not-found")
    audit(ctx.session, ctx.org_id, ctx.user_id, "off_limits.removed", entry_id)


async def notifications(ctx: Ctx, unread_only: bool, limit: int) -> list[NotificationOut]:
    prefs, _ = await user_settings(ctx.session, ctx.org_id, ctx.user_id)
    stmt = select(Notification).where(Notification.user_id == ctx.user_id)
    hidden = hidden_in_app(prefs)
    if hidden:
        stmt = stmt.where(Notification.kind.not_in(hidden))
    if unread_only:
        stmt = stmt.where(Notification.read_at.is_(None))
    rows = await ctx.session.scalars(stmt.order_by(Notification.created_at.desc()).limit(limit))
    return [_notification_out(n, ctx.lang) for n in rows.all()]


def _notification_out(n: Notification, locale: str) -> NotificationOut:
    out = NotificationOut.model_validate(n)
    if n.kind == "task_due" and n.link and n.link.startswith("/talent/"):
        overdue = n.message and n.message.get("key") == "task_due_overdue"
        title, _ = notification_text(
            {"key": "linked_task_overdue" if overdue else "linked_task_due"}, locale
        )
        return out.model_copy(update={"title": title, "body": None, "link": "/tasks"})
    if not n.message:
        return out
    title, body = notification_text(n.message, locale)
    return out.model_copy(update={"title": title, "body": body})


async def mark_read(ctx: Ctx, ids: list[str] | None) -> int:
    stmt = update(Notification).where(
        Notification.user_id == ctx.user_id, Notification.read_at.is_(None)
    )
    if ids:
        stmt = stmt.where(Notification.id.in_(ids))
    result = await ctx.session.execute(stmt.values(read_at=now()))
    return int(getattr(result, "rowcount", 0) or 0)
