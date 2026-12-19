import json
import os
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from actors import PASSWORD, Persona, join, sign_in


@dataclass(frozen=True)
class Endpoints:
    core: str
    api: str
    mailpit: str


def provision(endpoints: Endpoints, owner: Persona, demo: dict[str, Any], wanted: int) -> None:
    accounts: list[dict[str, str]] = demo.setdefault("seats", [])
    if len(accounts) >= wanted:
        return
    if not endpoints.mailpit:
        raise SystemExit(f"need {wanted} invited seats, have {len(accounts)} and no MAILPIT_URL")
    while len(accounts) < wanted:
        seat = join(endpoints, owner, name=f"Load Recruiter {len(accounts) + 1}", role="recruiter")
        accounts.append({"email": seat.email, "password": PASSWORD})


def seats(endpoints: Endpoints, demo: dict[str, Any], wanted: int) -> list[Persona]:
    owner = sign_in(endpoints, demo["email"], demo["password"]).login()
    provision(endpoints, owner, demo, wanted - 1)
    others = [
        sign_in(endpoints, a["email"], a["password"]).login() for a in demo["seats"][: wanted - 1]
    ]
    return [owner, *others]


def main(argv: list[str]) -> int:
    core, api, demo_file = argv[1], argv[2], Path(argv[3])
    endpoints = Endpoints(core, api, os.environ.get("MAILPIT_URL", ""))
    wanted = int(os.environ.get("LOAD_SEATS", "20"))
    demo = json.loads(demo_file.read_text(encoding="utf-8"))
    personas = seats(endpoints, demo, wanted)
    demo_file.write_text(json.dumps(demo, ensure_ascii=False, indent=1), encoding="utf-8")
    talent = personas[0].get("/v1/talent", limit=50)["items"]
    session = {
        "seats": [{"token": p.token, "org_id": p.org_id} for p in personas],
        "talent_ids": [t["id"] for t in talent],
    }
    sys.stdout.write(json.dumps(session) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
