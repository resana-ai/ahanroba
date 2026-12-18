from collections.abc import Callable

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ahanroba_api.domain import stages, texts
from ahanroba_api.domain.enums import PoolStage, ReplyClass, TimelineKind
from ahanroba_api.models import Pool, PoolMembership, PoolStageChange
from ahanroba_api.services.core import add_timeline, emit, now, org_locale
from ahanroba_common.events import PoolStageChanged


async def set_stage(
    session: AsyncSession,
    tenant_id: str,
    membership: PoolMembership,
    pool_name: str,
    stage: PoolStage,
    *,
    actor_id: str | None,
    reason: str,
    locale: str,
) -> None:
    previous = PoolStage(membership.stage)
    changed_at = now()
    membership.stage = str(stage)
    membership.stage_changed_at = changed_at
    membership.stage_changed_by = actor_id
    membership.stage_reason = reason
    session.add(
        PoolStageChange(
            tenant_id=tenant_id,
            pool_id=membership.pool_id,
            talent_ref=membership.talent_ref,
            from_stage=str(previous),
            to_stage=str(stage),
            reason=reason,
            changed_by=actor_id,
            at=changed_at,
        )
    )
    if membership.talent_ref.startswith("tal_"):
        await add_timeline(
            session,
            tenant_id,
            membership.talent_ref,
            TimelineKind.POOL_STAGE,
            summary=texts.text(
                "timeline.pool_stage",
                locale,
                pool=pool_name,
                stage=texts.text(f"pool.stage.{stage}", locale),
            ),
            ref=membership.pool_id,
            actor_id=actor_id,
            meta={"from": str(previous), "to": str(stage), "reason": reason},
        )
    emit(
        session,
        "ahanroba.pool.stage_changed",
        PoolStageChanged(
            pool_id=membership.pool_id,
            tenant_id=tenant_id,
            talent_ref=membership.talent_ref,
            from_stage=str(previous),
            to_stage=str(stage),
            changed_by=actor_id,
            reason=reason,
            changed_at=changed_at,
        ),
        tenant_id=tenant_id,
        key=membership.talent_ref,
    )


async def _advance(
    session: AsyncSession,
    tenant_id: str,
    talent_id: str,
    reason: str,
    target: Callable[[PoolMembership], PoolStage | None],
    actor_id: str | None = None,
) -> None:
    rows = (
        await session.execute(
            select(PoolMembership, Pool.name)
            .join(Pool, Pool.id == PoolMembership.pool_id)
            .where(PoolMembership.talent_ref == talent_id)
            .order_by(PoolMembership.id)
            .with_for_update(of=PoolMembership)
        )
    ).all()
    locale: str | None = None
    for membership, pool_name in rows:
        stage = target(membership)
        if stage is None or stage == membership.stage:
            continue
        locale = locale or await org_locale(session, tenant_id)
        await set_stage(
            session,
            tenant_id,
            membership,
            pool_name,
            stage,
            actor_id=actor_id,
            reason=reason,
            locale=locale,
        )


async def on_delivered(session: AsyncSession, tenant_id: str, talent_id: str) -> None:
    await _advance(
        session,
        tenant_id,
        talent_id,
        "message_delivered",
        lambda m: stages.after_delivery(PoolStage(m.stage)),
    )


async def on_reply(
    session: AsyncSession, tenant_id: str, talent_id: str, klass: ReplyClass
) -> None:
    await _advance(
        session,
        tenant_id,
        talent_id,
        f"reply:{klass}",
        lambda m: stages.after_reply(
            PoolStage(m.stage), klass, set_by_person=m.stage_changed_by is not None
        ),
    )


async def on_handed_off(
    session: AsyncSession, tenant_id: str, talent_id: str, actor_id: str
) -> None:
    await _advance(session, tenant_id, talent_id, "kadr", lambda _: PoolStage.HANDED_OFF, actor_id)


async def on_kadr_closed(
    session: AsyncSession, tenant_id: str, talent_id: str, stage: PoolStage
) -> None:
    """Kadr closed the application without a hire. Only people it still had are moved."""
    await _advance(
        session,
        tenant_id,
        talent_id,
        "kadr_closed",
        lambda m: stage if m.stage == PoolStage.HANDED_OFF else None,
    )
