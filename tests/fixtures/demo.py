import json
import sys
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from actors import PASSWORD, Persona, sign_up


@dataclass(frozen=True)
class Endpoints:
    core: str
    api: str


PEOPLE: list[dict[str, Any]] = [
    {
        "name_fa": "مریم نوری",
        "name_en": "Maryam Nouri",
        "headline": "DevOps engineer",
        "city": "Tehran",
        "experience_years": 7,
        "skills": ["kubernetes", "terraform", "linux", "go"],
    },
    {
        "name_fa": "علی کاظمی",
        "name_en": "Ali Kazemi",
        "headline": "Go backend developer",
        "city": "Tehran",
        "experience_years": 5,
        "skills": ["go", "postgresql", "kafka"],
    },
    {
        "name_fa": "سارا احمدی",
        "name_en": "Sara Ahmadi",
        "headline": "Frontend engineer",
        "city": "Isfahan",
        "experience_years": 6,
        "skills": ["react", "typescript", "nextjs"],
    },
    {
        "name_fa": "نیلوفر حسینی",
        "name_en": "Niloufar Hosseini",
        "headline": "Data scientist",
        "city": "Shiraz",
        "experience_years": 4,
        "skills": ["python", "pandas", "machine_learning"],
    },
    {
        "name_fa": "کاوه صالحی",
        "name_en": "Kaveh Salehi",
        "headline": "Product manager",
        "city": "Karaj",
        "experience_years": 9,
        "skills": ["figma"],
    },
    {
        "name_fa": "پریسا امینی",
        "name_en": "Parisa Amini",
        "headline": "Product designer",
        "city": "Tehran",
        "experience_years": 3,
        "skills": ["figma"],
    },
    {
        "name_fa": "رضا کریمی",
        "name_en": "Reza Karimi",
        "headline": "Android developer",
        "city": "Tabriz",
        "experience_years": 5,
        "skills": ["kotlin", "android"],
    },
    {
        "name_fa": "لیلا قاسمی",
        "name_en": "Leila Ghasemi",
        "headline": "Data engineer",
        "city": "Shiraz",
        "experience_years": 8,
        "skills": ["kafka", "python", "sql"],
    },
    {
        "name_fa": "امید جعفری",
        "name_en": "Omid Jafari",
        "headline": "QA engineer",
        "city": "Tehran",
        "experience_years": 6,
        "skills": ["python", "docker"],
    },
    {
        "name_fa": "حامد رضایی",
        "name_en": "Hamed Rezaei",
        "headline": "Flutter developer",
        "city": "Mashhad",
        "experience_years": 2,
        "skills": ["flutter"],
    },
    {
        "name_fa": "شیرین عزیزی",
        "name_en": "Shirin Azizi",
        "headline": "Full-stack developer",
        "city": "Karaj",
        "experience_years": 4,
        "skills": ["vue", "laravel", "php"],
    },
    {
        "name_fa": "بابک زند",
        "name_en": "Babak Zand",
        "headline": "Machine learning engineer",
        "city": "Tehran",
        "experience_years": 5,
        "skills": ["python", "machine_learning", "deep_learning"],
    },
]


COLLECTED_DAYS_AGO = (12, 25, 40, 64, 95, 130, 170, 210, 260, 330, 420, 520)


def payload(person: dict[str, Any], index: int) -> dict[str, Any]:
    slug = person["name_en"].lower().replace(" ", ".")
    return {
        **person,
        "contacts": [{"type": "email", "value": f"{slug}@example.test"}],
        "provenance": {
            "source_type": "cv_upload" if index % 3 else "referral",
            "lawful_basis": "candidate_submitted" if index % 3 else "referral_with_consent",
            "collected_at": (
                datetime.now(UTC) - timedelta(days=COLLECTED_DAYS_AGO[index])
            ).isoformat(),
            "evidence_ref": f"careers-inbox/2026-{index + 1:03d}",
        },
    }


def seed(core: str, api: str) -> dict[str, Any]:
    stack = Endpoints(core=core, api=api)
    owner: Persona = sign_up(stack, name="Negar Karimi", org="Northwind Talent Partners").login()
    ids = [owner.post("/v1/talent", payload(p, i))["id"] for i, p in enumerate(PEOPLE)]
    backend = owner.post(
        "/v1/pools",
        {
            "name": "Tehran backend & infrastructure",
            "description": "Go and platform engineers for the payments team",
            "visibility": "team",
        },
    )
    owner.post(f"/v1/pools/{backend['id']}/members", {"talent_refs": ids[:2] + ids[7:9]})
    design = owner.post("/v1/pools", {"name": "Product design"})
    owner.post(f"/v1/pools/{design['id']}/members", {"talent_refs": ids[4:6]})
    data = owner.post(
        "/v1/pools",
        {"name": "Data & machine learning", "description": "Analytics and ML hires for 1405"},
    )
    owner.post(
        f"/v1/pools/{data['id']}/members", {"talent_refs": [ids[i] for i in (2, 3, 6, 9, 10, 11)]}
    )
    stages = {
        backend["id"]: {"interested": [0], "contacted": [1], "replied": [7], "handed_off": [8]},
        design["id"]: {"contacted": [4], "not_now": [5]},
        data["id"]: {"interested": [2, 11], "contacted": [3, 6], "not_a_fit": [10]},
    }
    for pool_id, moves in stages.items():
        for stage, people in moves.items():
            owner.post(
                f"/v1/pools/{pool_id}/members/stage",
                {"talent_refs": [ids[i] for i in people], "stage": stage},
            )
    tag = owner.post("/v1/tags", {"name": "First interview", "color": "copper"})
    owner.post("/v1/talent/bulk", {"talent_ids": ids[:3], "action": "tag", "tag_id": tag["id"]})
    for i, title in ((0, "Follow up on the DevOps offer"), (2, "Schedule the technical interview")):
        owner.post(
            "/v1/tasks",
            {
                "talent_id": ids[i],
                "title": title,
                "due_at": (datetime.now(UTC) + timedelta(days=i + 1)).isoformat(),
            },
        )
    campaign = owner.post(
        "/v1/campaigns",
        {
            "name": "Go backend hiring",
            "role_title": "Backend developer",
            "audience": {"kind": "pool", "pool_id": backend["id"]},
        },
    )
    return {
        "email": owner.email,
        "password": PASSWORD,
        "org_id": owner.org_id,
        "campaign_id": campaign["id"],
    }


def main(argv: list[str]) -> int:
    core, api, out = argv[1], argv[2], Path(argv[3])
    out.write_text(json.dumps(seed(core, api), ensure_ascii=False, indent=1), encoding="utf-8")
    out.chmod(0o600)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
