import os
import secrets
import subprocess
import sys
from pathlib import Path

from actors import sign_up
from stack import ROOT, Stack

SCHEMATHESIS = Path(sys.executable).with_name("schemathesis")


def test_api_honours_its_openapi_contract(stack: Stack, tmp_path: Path) -> None:
    owner = sign_up(
        stack, name="Contract Inspector", org=f"Contract Agency {secrets.token_hex(3)}"
    ).login()
    report = tmp_path / "junit.xml"
    result = subprocess.run(
        [
            str(SCHEMATHESIS),
            "run",
            f"{stack.api}/openapi.json",
            "--checks",
            "all",
            "--max-examples",
            os.environ.get("AHANROBA_CONTRACT_EXAMPLES", "25"),
            "--workers",
            "4",
            "--header",
            f"Authorization: Bearer {owner.token}",
            "--header",
            f"X-Resana-Org: {owner.org_id}",
            "--header",
            "Accept-Language: en",
            "--report",
            "junit",
            "--report-junit-path",
            str(report),
            "--no-color",
        ],
        cwd=ROOT,
        env={**os.environ, "SCHEMATHESIS_HOOKS": "tests.contract.hooks"},
        capture_output=True,
        text=True,
        timeout=1800,
        check=False,
    )
    output = result.stdout + result.stderr
    assert result.returncode == 0, output[-12000:]
    assert "Server error" not in output
    assert "401 Unauthorized (" not in output, output[-4000:]
