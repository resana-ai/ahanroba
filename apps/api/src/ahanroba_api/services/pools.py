from collections.abc import Sequence

from sqlalchemy import ColumnElement, delete, func, select

from ahanroba_api.context import Ctx
from ahanroba_api.domain.enums import PoolSource, PoolStage, PoolVisibility, TimelineKind
from ahanroba_api.domain.roles import Action
from ahanroba_api.http import check_if_match
from ahanroba_api.models import Pool, PoolMembership, TalentRecord
from ahanroba_api.schemas.work import (
    MemberOut,
    MembersAdded,
    PoolIn,
    PoolOut,
    PoolPatch,
    StageMoved,
)
from ahanroba_api.services import stages as stages_svc
from ahanroba_api.services import talent as talent_svc
from ahanroba_api.services.core import add_timeline, audit, org_locale, org_text
from ahanroba_common.errors import Problem
from ahanroba_common.ids import new_id
from ahanroba_common.pagination import Page, decode_cursor, encode_cursor
from ahanroba_common.platform import CoreError, CoreUnavailable


def visible_to(ctx: Ctx) -> ColumnElement[bool]:
    return talent_svc.visible_pool(ctx)


async def _counts(ctx: Ctx, ids: Sequence[str]) -> dict[str, dict[PoolStage, int]]:
    if not ids:
        return {}
    rows = await ctx.session.execute(
        select(PoolMembership.pool_id, PoolMembership.stage, func.count())
        .where(PoolMembership.pool_id.in_(ids))
        .group_by(PoolMembership.pool_id, PoolMembership.stage)
    )
    counts: dict[str, dict[PoolStage, int]] = {}
    for pid, stage, n in rows.all():
        counts.setdefault(pid, {})[PoolStage(stage)] = int(n)
    return counts


def _out(pool: Pool, stage_counts: dict[PoolStage, int]) -> PoolOut:
    return PoolOut(
        id=pool.id,
        name=pool.name,
        description=pool.description,
        visibility=pool.visibility,
        shared_with_hiring_managers=pool.shared_with_hiring_managers,
        owner_id=pool.owner_id,
        mission_id=pool.mission_id,
        member_count=sum(stage_counts.values()),
        stage_counts=stage_counts,
        created_at=pool.created_at,
        version=pool.version,
    )


async def list_pools(ctx: Ctx) -> list[PoolOut]:
    pools = (
        await ctx.session.scalars(
            select(Pool).where(visible_to(ctx)).order_by(Pool.created_at.desc())
        )
    ).all()
    counts = await _counts(ctx, [p.id for p in pools])
    return [_out(p, counts.get(p.id, {})) for p in pools]


async def get_pool(ctx: Ctx, pool_id: str, *, write: bool = False) -> Pool:
    pool = await ctx.session.scalar(select(Pool).where(Pool.id == pool_id, visible_to(ctx)))
    if pool is None:
        raise Problem(404, "not-found")
    if write:
        ctx.require(Action.EDIT_RECORDS)
        if pool.visibility == PoolVisibility.PRIVATE and pool.owner_id != ctx.user_id:
            raise Problem(403, "forbidden")
    return pool


async def pool_out(ctx: Ctx, pool_id: str) -> PoolOut:
    pool = await get_pool(ctx, pool_id)
    return _out(pool, (await _counts(ctx, [pool.id])).get(pool.id, {}))


async def create(ctx: Ctx, body: PoolIn, *, mission_id: str | None = None) -> PoolOut:
    ctx.require(Action.EDIT_RECORDS)
    pool = Pool(
        id=new_id("pool"),
        tenant_id=ctx.org_id,
        name=body.name,
        description=body.description,
        owner_id=ctx.user_id,
        visibility=str(body.visibility),
        shared_with_hiring_managers=body.shared_with_hiring_managers
        and body.visibility == PoolVisibility.TEAM,
        mission_id=mission_id,
    )
    ctx.session.add(pool)
    await ctx.session.flush()
    await ctx.session.refresh(pool)
    return _out(pool, {})


async def update(ctx: Ctx, pool_id: str, body: PoolPatch, if_match: str) -> PoolOut:
    pool = await get_pool(ctx, pool_id, write=True)
    check_if_match(if_match, pool.version)
    for key, value in body.model_dump(exclude_unset=True).items():
        setattr(pool, key, str(value) if key == "visibility" and value is not None else value)
    if pool.visibility == PoolVisibility.PRIVATE:
        pool.shared_with_hiring_managers = False
    pool.bump()
    await ctx.session.flush()
    return await pool_out(ctx, pool_id)


async def remove(ctx: Ctx, pool_id: str) -> None:
    pool = await get_pool(ctx, pool_id, write=True)
    await ctx.session.delete(pool)


async def _network_snapshot(ctx: Ctx, profile_id: str) -> dict[str, object] | None:
    try:
        profile = await ctx.services.platform.get_profile(profile_id, org_id=ctx.org_id)
    except CoreError, CoreUnavailable:
        return None
    return {
        k: profile.get(k)
        for k in ("headline", "city", "experience_years", "skills")
        if k in profile.get("visible_fields", [])
    }


async def add_members(
    ctx: Ctx,
    pool_id: str,
    refs: Sequence[str],
    note: str | None,
    *,
    source: PoolSource = PoolSource.MANUAL,
) -> MembersAdded:
    await get_pool(ctx, pool_id, write=True)
    existing = set(
        (
            await ctx.session.scalars(
                select(PoolMembership.talent_ref).where(PoolMembership.pool_id == pool_id)
            )
        ).all()
    )
    own_ids = [r for r in refs if r.startswith("tal_")]
    valid_own = set(
        (
            await ctx.session.scalars(
                select(TalentRecord.id).where(
                    TalentRecord.id.in_(own_ids), TalentRecord.merged_into.is_(None)
                )
            )
        ).all()
    )
    added: list[str] = []
    skipped: list[dict[str, str]] = []
    for ref in dict.fromkeys(refs):
        if ref in existing:
            skipped.append({"ref": ref, "reason": "already_member"})
            continue
        snapshot = None
        if ref.startswith("network:"):
            snapshot = await _network_snapshot(ctx, ref.removeprefix("network:"))
            if snapshot is None:
                skipped.append({"ref": ref, "reason": "no_longer_discoverable"})
                continue
        elif ref not in valid_own:
            skipped.append({"ref": ref, "reason": "not_found"})
            continue
        ctx.session.add(
            PoolMembership(
                tenant_id=ctx.org_id,
                pool_id=pool_id,
                talent_ref=ref,
                added_by=ctx.user_id,
                source=str(source),
                note=note,
                snapshot=snapshot,
            )
        )
        if ref.startswith("tal_"):
            await add_timeline(
                ctx.session,
                ctx.org_id,
                ref,
                TimelineKind.POOL_ADDED,
                ref=pool_id,
                actor_id=ctx.user_id,
            )
        added.append(ref)
    await ctx.session.flush()
    audit(ctx.session, ctx.org_id, ctx.user_id, "pool.members_added", pool_id, count=len(added))
    return MembersAdded(added=added, skipped=skipped)


async def remove_members(ctx: Ctx, pool_id: str, refs: Sequence[str]) -> None:
    await get_pool(ctx, pool_id, write=True)
    await ctx.session.execute(
        delete(PoolMembership).where(
            PoolMembership.pool_id == pool_id, PoolMembership.talent_ref.in_(list(refs))
        )
    )


async def members(
    ctx: Ctx, pool_id: str, limit: int, cursor: str | None, stage: PoolStage | None = None
) -> Page[MemberOut]:
    await get_pool(ctx, pool_id)
    stmt = select(PoolMembership).where(PoolMembership.pool_id == pool_id)
    if stage is not None:
        stmt = stmt.where(PoolMembership.stage == stage)
    if cursor:
        stmt = stmt.where(PoolMembership.id < int(decode_cursor(cursor)[0]))
    rows = (
        await ctx.session.scalars(stmt.order_by(PoolMembership.id.desc()).limit(limit + 1))
    ).all()
    page = rows[:limit]
    own_ids = [m.talent_ref for m in page if m.talent_ref.startswith("tal_")]
    records = (
        await ctx.session.scalars(select(TalentRecord).where(TalentRecord.id.in_(own_ids)))
    ).all()
    summaries = {s.id: s for s in await talent_svc.summaries(ctx, records)}
    items = [
        MemberOut(
            talent_ref=m.talent_ref,
            source=m.source,
            note=m.note,
            added_by=m.added_by,
            added_at=m.added_at,
            stage=PoolStage(m.stage),
            stage_changed_at=m.stage_changed_at,
            stage_changed_by=m.stage_changed_by,
            stage_reason=m.stage_reason,
            talent=summaries.get(m.talent_ref),
            network=m.snapshot if m.talent_ref.startswith("network:") else None,
        )
        for m in page
    ]
    return Page(
        items=items, next_cursor=encode_cursor(rows[limit - 1].id) if len(rows) > limit else None
    )


async def move(ctx: Ctx, pool_id: str, refs: Sequence[str], stage: PoolStage) -> StageMoved:
    pool = await get_pool(ctx, pool_id, write=True)
    rows = (
        await ctx.session.scalars(
            select(PoolMembership)
            .where(PoolMembership.pool_id == pool_id, PoolMembership.talent_ref.in_(list(refs)))
            .with_for_update()
        )
    ).all()
    by_ref = {m.talent_ref: m for m in rows}
    locale = await org_locale(ctx.session, ctx.org_id)
    moved: list[str] = []
    skipped: list[dict[str, str]] = []
    for ref in dict.fromkeys(refs):
        membership = by_ref.get(ref)
        if membership is None:
            skipped.append({"ref": ref, "reason": "not_member"})
        elif membership.stage == stage:
            skipped.append({"ref": ref, "reason": "unchanged"})
        else:
            await stages_svc.set_stage(
                ctx.session,
                ctx.org_id,
                membership,
                pool.name,
                stage,
                actor_id=ctx.user_id,
                reason="manual",
                locale=locale,
            )
            moved.append(ref)
    await ctx.session.flush()
    audit(
        ctx.session,
        ctx.org_id,
        ctx.user_id,
        "pool.stage_moved",
        pool_id,
        stage=str(stage),
        count=len(moved),
    )
    return StageMoved(moved=moved, skipped=skipped)


async def ensure_mission_pool(ctx: Ctx, mission_id: str, title: str) -> str:
    existing = await ctx.session.scalar(select(Pool.id).where(Pool.mission_id == mission_id))
    if existing:
        return existing
    pool = Pool(
        id=new_id("pool"),
        tenant_id=ctx.org_id,
        name=(await org_text(ctx.session, ctx.org_id, "pool.mission", title=title))[:200],
        owner_id=ctx.user_id,
        visibility=str(PoolVisibility.TEAM),
        mission_id=mission_id,
    )
    ctx.session.add(pool)
    await ctx.session.flush()
    return pool.id
