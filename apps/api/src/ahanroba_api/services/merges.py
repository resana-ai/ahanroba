from datetime import date, timedelta
from typing import Any

from sqlalchemy import or_, select, update

from ahanroba_api.campaigns.lifecycle import stop_active_enrollments
from ahanroba_api.context import Ctx
from ahanroba_api.domain.enums import MergeStatus, RecordStatus, TimelineKind
from ahanroba_api.domain.records import merge_fields, stricter_status
from ahanroba_api.domain.roles import Action
from ahanroba_api.models import (
    ContactPoint,
    ContactPreference,
    MergeHistory,
    MergeSuggestion,
    Note,
    PoolMembership,
    Provenance,
    Reply,
    TalentRecord,
    TalentTag,
    Task,
    TimelineEvent,
)
from ahanroba_api.schemas.talent import MergeIn, MergeOut, MergeSuggestionOut
from ahanroba_api.services import contactability as cty
from ahanroba_api.services import talent as talent_svc
from ahanroba_api.services.core import add_timeline, audit, emit_index, now, org_text
from ahanroba_common.errors import Problem
from ahanroba_common.ids import new_id
from ahanroba_common.pagination import Page, decode_cursor, encode_cursor

UNMERGE_WINDOW = timedelta(days=30)
KADR_FIELDS = (
    "kadr_candidate_ref",
    "kadr_status",
    "kadr_job_title",
    "kadr_status_at",
    "kadr_checked_at",
)
_MOVABLE = (ContactPoint, Provenance, Note, TimelineEvent, ContactPreference, Task, Reply)


async def suggestions(ctx: Ctx, limit: int, cursor: str | None) -> Page[MergeSuggestionOut]:
    ctx.require(Action.VIEW_RECORDS)
    stmt = select(MergeSuggestion).where(MergeSuggestion.status == MergeStatus.PENDING)
    if cursor:
        stmt = stmt.where(MergeSuggestion.id < str(decode_cursor(cursor)[0]))
    rows = (
        await ctx.session.scalars(stmt.order_by(MergeSuggestion.id.desc()).limit(limit + 1))
    ).all()
    page = rows[:limit]
    ids = {i for s in page for i in (s.a, s.b)}
    records = (
        await ctx.session.scalars(select(TalentRecord).where(TalentRecord.id.in_(ids)))
    ).all()
    by_id = {s.id: s for s in await talent_svc.summaries(ctx, records)}
    items = [
        MergeSuggestionOut(
            id=s.id,
            a=by_id[s.a],
            b=by_id[s.b],
            signals=s.signals,
            score=s.score,
            status=s.status,
            created_at=s.created_at,
        )
        for s in page
        if s.a in by_id and s.b in by_id
    ]
    return Page(
        items=items, next_cursor=encode_cursor(rows[limit - 1].id) if len(rows) > limit else None
    )


async def dismiss(ctx: Ctx, suggestion_id: str) -> None:
    ctx.require(Action.EDIT_RECORDS)
    s = await ctx.session.get(MergeSuggestion, suggestion_id, with_for_update=True)
    if s is None or s.tenant_id != ctx.org_id:
        raise Problem(404, "not-found")
    if s.status != MergeStatus.PENDING:
        raise Problem(409, "invalid-state", detail="suggestion already reviewed")
    s.status = str(MergeStatus.DISMISSED)
    s.decided_by = ctx.user_id
    s.decided_at = now()


async def merge(ctx: Ctx, survivor_id: str, body: MergeIn) -> MergeOut:
    ctx.require(Action.EDIT_RECORDS)
    if survivor_id == body.other_id:
        raise Problem(422, "validation-error", detail="cannot merge a record into itself")
    # Opposite choices by two reviewers must acquire the same row locks in order.
    records = {
        ref: await talent_svc.load(ctx, ref, for_update=True)
        for ref in sorted((survivor_id, body.other_id))
    }
    survivor, other = records[survivor_id], records[body.other_id]
    if body.suggestion_id:
        suggestion = await ctx.session.get(
            MergeSuggestion, body.suggestion_id, with_for_update=True
        )
        if (
            suggestion is None
            or suggestion.tenant_id != ctx.org_id
            or {suggestion.a, suggestion.b} != {survivor.id, other.id}
        ):
            raise Problem(404, "not-found")
        if suggestion.status != MergeStatus.PENDING:
            raise Problem(409, "invalid-state", detail="suggestion already reviewed")
    if survivor.merged_into or other.merged_into:
        raise Problem(409, "invalid-state", detail="one of the records is already merged")
    survivor_snap = talent_svc.snapshot(survivor)
    other_snap = talent_svc.snapshot(other)
    merged = merge_fields(
        {**survivor_snap, "location": survivor.location},
        {**other_snap, "location": other.location},
        survivor_resume=survivor.resume_date,
        other_resume=other.resume_date,
        choices=body.choices,
    )
    for key in (
        "name_fa",
        "name_en",
        "headline",
        "location",
        "remote_ok",
        "experience_years",
        "summary",
    ):
        setattr(survivor, key, merged.get(key))
    survivor.skills = merged["skills"]
    survivor.industries = merged["industries"]
    survivor.companies = merged["companies"]
    survivor.experiences = merged["experiences"]
    if other.resume_date and (
        survivor.resume_date is None or other.resume_date > survivor.resume_date
    ):
        survivor.resume_date = other.resume_date
        survivor.resume_file_key = other.resume_file_key or survivor.resume_file_key
        survivor.resume_text = other.resume_text or survivor.resume_text
    survivor.status = str(
        stricter_status(RecordStatus(survivor.status), RecordStatus(other.status))
    )
    if other.snooze_until and (
        survivor.snooze_until is None or other.snooze_until > survivor.snooze_until
    ):
        survivor.snooze_until = other.snooze_until
    if other.last_interaction_at and (
        survivor.last_interaction_at is None
        or other.last_interaction_at > survivor.last_interaction_at
    ):
        survivor.last_interaction_at = other.last_interaction_at
        survivor.retention_until = other.retention_until
    survivor.resana_profile_ref = survivor.resana_profile_ref or other.resana_profile_ref
    if survivor.kadr_candidate_ref is None:
        for key in KADR_FIELDS:
            setattr(survivor, key, getattr(other, key))
    survivor.bump()
    moved: dict[str, list[str]] = {}
    for model in _MOVABLE:
        ids = list(
            (await ctx.session.scalars(select(model.id).where(model.talent_id == other.id))).all()
        )
        if ids:
            await ctx.session.execute(
                update(model).where(model.id.in_(ids)).values(talent_id=survivor.id)
            )
            moved[model.__tablename__] = [str(i) for i in ids]
    survivor_tags = set(
        (
            await ctx.session.scalars(
                select(TalentTag.tag_id).where(TalentTag.talent_id == survivor.id)
            )
        ).all()
    )
    for tt in (
        await ctx.session.scalars(select(TalentTag).where(TalentTag.talent_id == other.id))
    ).all():
        if tt.tag_id not in survivor_tags:
            ctx.session.add(
                TalentTag(
                    tenant_id=ctx.org_id,
                    talent_id=survivor.id,
                    tag_id=tt.tag_id,
                    added_by=ctx.user_id,
                )
            )
        await ctx.session.delete(tt)
    survivor_pools = set(
        (
            await ctx.session.scalars(
                select(PoolMembership.pool_id).where(PoolMembership.talent_ref == survivor.id)
            )
        ).all()
    )
    for pm in (
        await ctx.session.scalars(
            select(PoolMembership).where(PoolMembership.talent_ref == other.id)
        )
    ).all():
        if pm.pool_id in survivor_pools:
            await ctx.session.delete(pm)
        else:
            pm.talent_ref = survivor.id
    await stop_active_enrollments(ctx.services, ctx.session, ctx.org_id, [other.id], "merged")
    other.merged_into = survivor.id
    other.status = str(RecordStatus.ARCHIVED)
    history = MergeHistory(
        id=new_id("mrg"),
        tenant_id=ctx.org_id,
        survivor_id=survivor.id,
        merged_id=other.id,
        survivor_snapshot=survivor_snap,
        merged_snapshot=other_snap,
        moved=moved,
        merged_by=ctx.user_id,
    )
    ctx.session.add(history)
    await ctx.session.execute(
        update(MergeSuggestion)
        .where(
            MergeSuggestion.a.in_([survivor.id, other.id]),
            MergeSuggestion.b.in_([survivor.id, other.id]),
            MergeSuggestion.status == MergeStatus.PENDING,
        )
        .values(status=str(MergeStatus.MERGED), decided_by=ctx.user_id, decided_at=now())
    )
    # Do not label other possible matches for the survivor as already merged.
    await ctx.session.execute(
        update(MergeSuggestion)
        .where(
            or_(MergeSuggestion.a == other.id, MergeSuggestion.b == other.id),
            MergeSuggestion.status == MergeStatus.PENDING,
        )
        .values(status=str(MergeStatus.DISMISSED), decided_by=ctx.user_id, decided_at=now())
    )
    await add_timeline(
        ctx.session,
        ctx.org_id,
        survivor.id,
        TimelineKind.MERGED,
        ref=other.id,
        actor_id=ctx.user_id,
        summary=await org_text(ctx.session, ctx.org_id, "timeline.records_merged"),
    )
    await ctx.session.flush()
    verdicts = await cty.recompute(ctx.session, ctx.org_id, [survivor.id, other.id])
    emit_index(ctx.session, ctx.org_id, [survivor.id])
    emit_index(ctx.session, ctx.org_id, [other.id], "delete")
    audit(ctx.session, ctx.org_id, ctx.user_id, "talent.merged", survivor.id, merged=other.id)
    return MergeOut(
        survivor_id=survivor.id,
        merged_id=other.id,
        merge_id=history.id,
        contactability={ch: str(v.state) for ch, v in verdicts.get(survivor.id, {}).items()},
    )


def _restore(record: TalentRecord, snap: dict[str, Any]) -> None:
    for key in (
        "name_fa",
        "name_en",
        "headline",
        "location",
        "remote_ok",
        "experience_years",
        "skills",
        "industries",
        "companies",
        "experiences",
        "education",
        "summary",
        "resume_file_key",
        "status",
        "resume_version",
    ):
        if key in snap:
            setattr(record, key, snap[key])
    record.resume_date = (
        date.fromisoformat(snap["resume_date"]) if snap.get("resume_date") else None
    )


async def unmerge(ctx: Ctx, talent_id: str, merge_id: str | None) -> MergeOut:
    ctx.require(Action.UNMERGE)
    stmt = select(MergeHistory).where(
        or_(MergeHistory.survivor_id == talent_id, MergeHistory.merged_id == talent_id),
        MergeHistory.unmerged_at.is_(None),
    )
    if merge_id:
        stmt = stmt.where(MergeHistory.id == merge_id)
    history = await ctx.session.scalar(stmt.order_by(MergeHistory.merged_at.desc()))
    if history is None:
        raise Problem(404, "not-found", detail="no merge to undo")
    if now() - history.merged_at > UNMERGE_WINDOW:
        raise Problem(410, "revert-window-closed", detail="Merges can be undone within 30 days")
    survivor = await ctx.session.get(
        TalentRecord, history.survivor_id, with_for_update={"key_share": True}
    )
    other = await ctx.session.get(
        TalentRecord, history.merged_id, with_for_update={"key_share": True}
    )
    if survivor is None or other is None:
        raise Problem(409, "invalid-state", detail="a merged record no longer exists")
    _restore(survivor, history.survivor_snapshot)
    _restore(other, history.merged_snapshot)
    other.merged_into = None
    if survivor.kadr_candidate_ref == other.kadr_candidate_ref:
        for key in KADR_FIELDS:
            setattr(survivor, key, None)
    survivor.bump()
    other.bump()
    model_by_table = {m.__tablename__: m for m in _MOVABLE}
    for table, ids in history.moved.items():
        model = model_by_table.get(table)
        if model is not None and ids:
            await ctx.session.execute(
                update(model).where(model.id.in_(ids)).values(talent_id=other.id)
            )
    history.unmerged_at = now()
    await add_timeline(
        ctx.session,
        ctx.org_id,
        survivor.id,
        TimelineKind.MERGED,
        ref=other.id,
        actor_id=ctx.user_id,
        summary=await org_text(ctx.session, ctx.org_id, "timeline.merge_undone"),
    )
    await ctx.session.flush()
    verdicts = await cty.recompute(ctx.session, ctx.org_id, [survivor.id, other.id])
    emit_index(ctx.session, ctx.org_id, [survivor.id, other.id])
    audit(ctx.session, ctx.org_id, ctx.user_id, "talent.unmerged", survivor.id, restored=other.id)
    return MergeOut(
        survivor_id=survivor.id,
        merged_id=other.id,
        merge_id=history.id,
        contactability={ch: str(v.state) for ch, v in verdicts.get(survivor.id, {}).items()},
    )
