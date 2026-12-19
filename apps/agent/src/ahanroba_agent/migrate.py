import argparse
import os
from pathlib import Path

from alembic import command
from alembic.config import Config


def config() -> Config:
    path = Path(
        os.environ.get(
            "AHANROBA_AGENT_ALEMBIC_INI", Path(__file__).resolve().parents[2] / "alembic.ini"
        )
    )
    cfg = Config(str(path))
    # The migration job needs its database connection, not API or storage secrets.
    if dsn := os.environ.get("AHANROBA_AGENT_DATABASE_URL"):
        cfg.set_main_option("sqlalchemy.url", dsn.replace("%", "%%"))
    return cfg


def upgrade(revision: str = "head") -> None:
    command.upgrade(config(), revision)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Upgrade the Ahanroba agent database")
    parser.add_argument("action", choices=["upgrade"])
    parser.add_argument("revision", nargs="?", default="head")
    args = parser.parse_args(argv)
    upgrade(args.revision)


if __name__ == "__main__":
    main()
