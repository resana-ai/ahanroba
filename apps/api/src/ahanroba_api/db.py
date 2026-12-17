from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Any, ClassVar

from sqlalchemy import Connection, DateTime, Integer, MetaData, String, event, func, text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, SessionTransaction, mapped_column

from ahanroba_common.auth import Principal

ACTOR_KEY = "ahanroba.actor"

NAMING = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING)
    type_annotation_map: ClassVar[dict[Any, Any]] = {datetime: DateTime(timezone=True)}


class TenantMixin:
    tenant_id: Mapped[str] = mapped_column(String(64), index=True)


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())


class VersionMixin:
    version: Mapped[int] = mapped_column(Integer, default=1, server_default="1")

    def bump(self) -> None:
        self.version = (self.version or 0) + 1


def create_sessionmaker(
    url: str, **kwargs: Any
) -> tuple[AsyncEngine, async_sessionmaker[AsyncSession]]:
    engine = create_async_engine(
        url,
        pool_size=kwargs.pop("pool_size", 10),
        max_overflow=kwargs.pop("max_overflow", 5),
        pool_pre_ping=True,
        pool_recycle=1800,
        hide_parameters=kwargs.pop("hide_parameters", True),
        **kwargs,
    )
    return engine, async_sessionmaker(engine, expire_on_commit=False)


async def set_tenant(session: AsyncSession, tenant_id: str | None) -> None:
    if tenant_id is None:
        await session.execute(text("select set_config('app.rls_bypass', 'on', true)"))
    else:
        await session.execute(
            text("select set_config('app.tenant_id', :t, true)"), {"t": tenant_id}
        )


def bind_tenant(session: AsyncSession, tenant_id: str | None) -> None:
    def scope(_: Session, __: SessionTransaction, connection: Connection) -> None:
        if tenant_id is None:
            connection.execute(text("select set_config('app.rls_bypass', 'on', true)"))
        else:
            connection.execute(
                text("select set_config('app.tenant_id', :t, true)"), {"t": tenant_id}
            )

    event.listen(session.sync_session, "after_begin", scope)


def mark_actor(session: AsyncSession, principal: Principal) -> None:
    """Remember the agent acting for the caller, so every audit entry names its run."""
    if principal.actor is not None:
        session.info[ACTOR_KEY] = principal.actor.as_meta()


def actor_meta(session: AsyncSession) -> dict[str, str]:
    return dict(session.info.get(ACTOR_KEY) or {})


@asynccontextmanager
async def tenant_session(
    sessionmaker: async_sessionmaker[AsyncSession], tenant_id: str | None
) -> AsyncIterator[AsyncSession]:
    async with sessionmaker() as session:
        bind_tenant(session, tenant_id)
        async with session.begin():
            yield session


async def one_at_a_time(session: AsyncSession, what: str) -> None:
    """Let one transaction at a time use ``what`` up: a limit is counted and taken in one step,
    so two requests at the same moment cannot both take the last place."""
    await session.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:what, 0))"), {"what": what}
    )
