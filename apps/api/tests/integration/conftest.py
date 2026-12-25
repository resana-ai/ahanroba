import asyncio
import os
import secrets
from collections.abc import AsyncIterator, Iterator

import asyncpg
import pytest
from alembic import command
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from ahanroba_api.migrate import config

IMAGE = os.environ.get("AHANROBA_TEST_PG_IMAGE", "mirror.gcr.io/library/postgres:18-alpine")
APP_PASSWORD = secrets.token_urlsafe(12)


def _on_running_server(admin: str) -> Iterator[str]:
    """A throwaway database on a PostgreSQL that already runs, for machines without Docker."""
    name = f"ahanroba_test_{secrets.token_hex(4)}"
    base = admin.rsplit("/", 1)[0]

    async def run(url: str, *statements: str) -> None:
        conn = await asyncpg.connect(url)
        try:
            for statement in statements:
                await conn.execute(statement)
        finally:
            await conn.close()

    asyncio.run(
        run(
            admin,
            f"CREATE DATABASE {name}",
            "DO $$ BEGIN CREATE ROLE ahanroba_app NOSUPERUSER NOBYPASSRLS; "
            "EXCEPTION WHEN duplicate_object THEN NULL; END $$",
            f"CREATE ROLE {name} LOGIN PASSWORD '{APP_PASSWORD}' NOSUPERUSER NOBYPASSRLS "
            "IN ROLE ahanroba_app",
        )
    )
    alembic = config()
    owner = f"{base}/{name}".replace("postgresql://", "postgresql+asyncpg://")
    alembic.set_main_option("sqlalchemy.url", owner)
    command.upgrade(alembic, "head")
    yield f"postgresql+asyncpg://{name}:{APP_PASSWORD}@{owner.split('@', 1)[1]}"
    asyncio.run(
        run(admin, f"DROP DATABASE IF EXISTS {name} WITH (FORCE)", f"DROP ROLE IF EXISTS {name}")
    )


@pytest.fixture(scope="session")
def database() -> Iterator[str]:
    admin = os.environ.get("AHANROBA_TEST_PG_ADMIN")
    if admin:
        yield from _on_running_server(admin)
        return
    os.environ.setdefault("TESTCONTAINERS_RYUK_DISABLED", "true")
    from testcontainers.community.postgres import PostgresContainer

    with PostgresContainer(IMAGE, driver="asyncpg") as pg:
        owner = pg.get_connection_url()

        async def roles() -> None:
            conn = await asyncpg.connect(owner.replace("+asyncpg", ""))
            try:
                await conn.execute(
                    f"CREATE ROLE ahanroba_app LOGIN PASSWORD '{APP_PASSWORD}' "
                    "NOSUPERUSER NOBYPASSRLS"
                )
            finally:
                await conn.close()

        asyncio.run(roles())
        alembic = config()
        alembic.set_main_option("sqlalchemy.url", owner)
        command.upgrade(alembic, "head")
        user_part, host_part = owner.split("@", 1)
        yield f"{user_part.split('://', 1)[0]}://ahanroba_app:{APP_PASSWORD}@{host_part}"


@pytest.fixture
async def sessions(database: str) -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    engine = create_async_engine(database)
    yield async_sessionmaker(engine, expire_on_commit=False)
    await engine.dispose()
