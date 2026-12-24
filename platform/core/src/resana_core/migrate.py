import os
from pathlib import Path

from alembic import command
from alembic.config import Config


def _root() -> Path:
    return Path(os.environ.get("CORE_MIGRATIONS_ROOT", Path(__file__).resolve().parents[2]))


def alembic_config(database_url: str) -> Config:
    root = _root()
    cfg = Config(str(root / "alembic.ini"))
    cfg.set_main_option("script_location", str(root / "migrations"))
    cfg.set_main_option("sqlalchemy.url", database_url)
    return cfg


def upgrade(database_url: str, revision: str = "head") -> None:
    command.upgrade(alembic_config(database_url), revision)
