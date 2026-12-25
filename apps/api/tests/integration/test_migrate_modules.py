"""Module commands must apply migrations, fail on typos and allow safe restarts."""

import asyncio
import os
import secrets
import sys
from collections.abc import Callable

import asyncpg
import pytest
from alembic.script import ScriptDirectory

from ahanroba_agent import migrate as agent
from ahanroba_api import migrate as api


@pytest.mark.parametrize("main", [api.main, agent.main])
def test_only_explicit_upgrades_are_supported(main: Callable[[list[str]], None]) -> None:
    with pytest.raises(SystemExit) as error:
        main(["upgarde", "head"])
    assert error.value.code == 2


@pytest.mark.integration
def test_module_and_image_entrypoints_apply_the_same_migrations() -> None:
    admin = os.environ.get("AHANROBA_TEST_PG_ADMIN")
    if not admin:
        pytest.skip("Requires the owner of disposable PostgreSQL")
    asyncio.run(exercise(admin))


async def exercise(admin: str) -> None:
    name = "ahanroba_cli_" + secrets.token_hex(6)
    url = f"{admin.rsplit('/', 1)[0]}/{name}"
    dsn = url.replace("postgresql://", "postgresql+asyncpg://")
    env = {**os.environ, "AHANROBA_DATABASE_URL": dsn, "AHANROBA_AGENT_DATABASE_URL": dsn}
    owner = await asyncpg.connect(admin)
    try:
        await owner.execute(f"CREATE DATABASE {name}")
        try:
            connection = await asyncpg.connect(url)
            try:
                for package, module, query in [
                    ("ahanroba_api", api, "SELECT version_num FROM public.alembic_version"),
                    (
                        "ahanroba_agent",
                        agent,
                        "SELECT version_num FROM ahanroba_agent.alembic_version",
                    ),
                ]:
                    head = ScriptDirectory.from_config(module.config()).get_current_head()
                    for args in [(package + ".migrate", "upgrade", "head"), (package, "migrate")]:
                        process = await asyncio.create_subprocess_exec(
                            sys.executable, "-m", *args, env=env
                        )
                        assert await process.wait() == 0
                        applied = await connection.fetchval(query)
                        assert applied == head
            finally:
                await connection.close()
        finally:
            await owner.execute(f"DROP DATABASE {name} WITH (FORCE)")
    finally:
        await owner.close()
