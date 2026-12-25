import subprocess
import sys
from pathlib import Path

from stack import ROOT, Stack

ALEMBIC = Path(sys.executable).with_name("alembic")


def test_api_migrations_build_the_schema_the_models_describe(stack: Stack, tmp_path: Path) -> None:
    source = (ROOT / "apps/api/alembic.ini").read_text()
    url = stack.env["migrate_api"]["AHANROBA_DATABASE_URL"].replace("%", "%%")
    ini = tmp_path / "alembic.ini"
    ini.write_text(
        source.replace(
            "script_location = %(here)s/migrations",
            f"script_location = {ROOT / 'apps/api/migrations'}\nsqlalchemy.url = {url}",
        )
    )
    result = subprocess.run(
        [str(ALEMBIC), "-c", str(ini), "check"],
        cwd=ROOT / "apps/api",
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "No new upgrade operations detected" in result.stdout + result.stderr
