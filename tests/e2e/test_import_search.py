import secrets
from datetime import UTC, datetime
from typing import Any

from actors import Persona, eventually, sign_up, upload_import, wait_import
from cvs import EICAR, EN_CVS, FA_CVS, make_docx, make_pdf, make_xlsx, make_zip
from stack import Stack

FA_BASIS = {
    "lawful_basis": "candidate_submitted",
    "source_type": "cv_upload",
    "source_description": "رزومه‌های ارسالی به ایمیل استخدام",
}
EN_BASIS = {
    "lawful_basis": "candidate_submitted",
    "source_type": "cv_upload",
    "source_description": "CVs sent to the careers inbox",
}
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
FA_MAPPING = {
    "نام و نام خانوادگی": "full_name",
    "ایمیل": "email",
    "موبایل": "phone",
    "شهر": "city",
    "مهارت‌ها": "skills",
    "سابقه": "experience_years",
    "جنسیت": "do_not_import",
}
EN_MAPPING = {
    "Full name": "full_name",
    "Email": "email",
    "Mobile": "phone",
    "Job title": "headline",
    "City": "city",
    "Remote": "remote_ok",
    "Skills": "skills",
    "Experience": "experience_years",
    "Gender": "do_not_import",
}


def owner_of(stack: Stack) -> Persona:
    return sign_up(stack, name="Negar Karimi", org=f"Talent Agency {secrets.token_hex(2)}").login()


def import_bank(
    owner: Persona,
    name: str,
    files: dict[str, tuple[bytes, str]],
    basis: dict[str, Any],
    mapping: dict[str, str],
    sensitive: str,
) -> dict[str, Any]:
    batch = upload_import(owner, name, files, basis)
    state = wait_import(owner, str(batch["id"]), {"mapping", "ready_to_commit"})
    if state["status"] == "mapping":
        proposal = state["mapping_proposal"] or {}
        assert sensitive in proposal.get("sensitive_columns", [])
        assert proposal["mapping"][sensitive]["field"] == "do_not_import"
        resp = owner.api.put(f"/v1/imports/{batch['id']}/mapping", json={"mapping": mapping})
        assert resp.status_code == 200, resp.text
        wait_import(owner, str(batch["id"]), {"ready_to_commit"})
    owner.post(f"/v1/imports/{batch['id']}/commit")
    return wait_import(owner, str(batch["id"]), {"committed"})


def persian_bank(owner: Persona) -> dict[str, Any]:
    cvs = {f"cvs/fa_{i}.docx": make_docx(lines) for i, lines in enumerate(FA_CVS)}
    cvs["cvs/en_0.pdf"] = make_pdf(EN_CVS[0])
    cvs["cvs/eicar.txt"] = EICAR
    sheet = make_xlsx(
        [
            list(FA_MAPPING),
            [
                "نیلوفر حسینی",
                "niloufar@mail.example",
                "09124445566",
                "تهران",
                "Python، Django",
                "۳ سال",
                "زن",
            ],
            ["علی رضایی", "ali.rezaei@mail.example", "", "تهران", "Go", "۶", "مرد"],
        ]
    )
    return import_bank(
        owner,
        "رزومه‌های پاییز",
        {"cvs.zip": (make_zip(cvs), "application/zip"), "bank.xlsx": (sheet, XLSX)},
        FA_BASIS,
        FA_MAPPING,
        "جنسیت",
    )


def fresh_date(lines: list[str]) -> list[str]:
    today = datetime.now(UTC).date().isoformat()
    return [f"Date: {today}" if line.startswith("Date:") else line for line in lines]


def english_bank(owner: Persona) -> dict[str, Any]:
    cvs = {
        "cvs/reza_ahmadi.pdf": make_pdf(EN_CVS[0]),
        "cvs/sara_moradi.docx": make_docx(EN_CVS[1]),
        "cvs/daniel_novak.docx": make_docx(fresh_date(EN_CVS[2])),
        "cvs/emma_clarke.pdf": make_pdf(EN_CVS[3]),
        "cvs/eicar.txt": EICAR,
    }
    sheet = make_xlsx(
        [
            list(EN_MAPPING),
            [
                "Olivia Grant",
                "olivia.grant@mail.example",
                "+44 7700 900789",
                "DevOps Engineer",
                "Lisbon",
                "Yes",
                "Kubernetes, Terraform, Linux",
                "5 years",
                "Female",
            ],
            [
                "Daniel Novak",
                "daniel.novak@mail.example",
                "",
                "Senior Backend Engineer",
                "London",
                "",
                "Go",
                "7",
                "Male",
            ],
        ]
    )
    return import_bank(
        owner,
        "Autumn CVs",
        {"cvs.zip": (make_zip(cvs), "application/zip"), "bank.xlsx": (sheet, XLSX)},
        EN_BASIS,
        EN_MAPPING,
        "Gender",
    )


def search(owner: Persona, query: str, scope: str = "own") -> list[str]:
    found = owner.api.post("/v1/search", json={"query": query, "scope": scope})
    assert found.status_code == 200, found.text
    return [i["display_name"] for i in found.json()[scope]["items"]]


def test_english_cv_import_index_and_search(stack: Stack) -> None:
    owner = owner_of(stack)
    final = english_bank(owner)
    assert "Gender" in final["dropped_columns"]
    stats = final["stats"]
    assert stats["created"] >= 5, stats
    assert stats["duplicates_in_batch"] >= 1, stats
    assert "infected" in {e["reason"] for e in final["error_summary"]}
    talent = owner.get("/v1/talent", limit=50)["items"]
    names = {t["display_name"] for t in talent}
    expected = {"Reza Ahmadi", "Sara Moradi", "Daniel Novak", "Emma Clarke", "Olivia Grant"}
    assert expected <= names, names
    by_name = {t["display_name"]: t for t in talent}
    assert by_name["Reza Ahmadi"]["contactability"]["email"] == "re_permission_only"
    assert by_name["Daniel Novak"]["contactability"]["email"] == "allowed"
    assert by_name["Olivia Grant"]["remote_ok"] is True
    assert by_name["Olivia Grant"]["headline"] == "DevOps Engineer"
    resumes = stack.sql(
        "select resume_text from talent_records where tenant_id = $1 and name_en = $2",
        owner.org_id,
        "Daniel Novak",
    )
    assert resumes
    assert "1991" not in (resumes[0][0] or "")
    emma = stack.sql(
        "select resume_text from talent_records where tenant_id = $1 and name_en = $2",
        owner.org_id,
        "Emma Clarke",
    )
    assert "Married" not in (emma[0][0] or "")

    def go_search() -> list[str] | None:
        hits = search(owner, "senior Go backend engineer for payment systems")
        return hits if {"Daniel Novak", "Reza Ahmadi"} <= set(hits[:3]) else None

    hits = eventually(go_search, 120, 2, "English talent indexed and searchable")
    assert "Emma Clarke" not in hits[:2]
    explained = owner.api.post(
        "/v1/search", json={"query": "golang backend developer", "scope": "own"}
    ).json()
    assert explained["own"]["items"][0]["reasons"]
    assert explained["parsed_filters"].get("skills")
    assert "Olivia Grant" in search(owner, "devops kubernetes remote")[:3]
    rejected = owner.api.post("/v1/search", json={"query": "single female backend developer"})
    assert rejected.status_code == 422
    assert rejected.json()["type"].endswith("/sensitive-filter-rejected")
    assert rejected.json()["title"] == "Filtering on a sensitive attribute is not allowed"


def test_persian_cv_import_index_and_search(stack: Stack) -> None:
    owner = owner_of(stack)
    final = persian_bank(owner)
    assert "جنسیت" in final["dropped_columns"]
    stats = final["stats"]
    assert stats["created"] >= 5, stats
    assert stats["duplicates_in_batch"] >= 1, stats
    assert "infected" in {e["reason"] for e in final["error_summary"]}
    talent = owner.get("/v1/talent", limit=50)["items"]
    names = {t["display_name"] for t in talent}
    assert {"علی رضایی", "مریم صادقی", "Reza Ahmadi", "نیلوفر حسینی"} <= names, names
    by_name = {t["display_name"]: t for t in talent}
    assert by_name["علی رضایی"]["contactability"]["email"] == "re_permission_only"
    assert by_name["مریم صادقی"]["contactability"]["email"] == "allowed"
    assert by_name["نیلوفر حسینی"]["experience_years"] == 3
    resumes = stack.sql(
        "select resume_text from talent_records where tenant_id = $1 and name_fa = $2",
        owner.org_id,
        "علی رضایی",
    )
    assert resumes
    assert "۱۳۷۰" not in (resumes[0][0] or "")
    assert "1370" not in (resumes[0][0] or "")

    reader = owner.speaking("fa")

    def go_search() -> list[str] | None:
        hits = search(reader, "برنامه نویس Go بک اند تهران")
        return hits if {"Reza Ahmadi", "علی رضایی"} <= set(hits[:3]) else None

    hits = eventually(go_search, 120, 2, "Persian talent indexed and searchable")
    assert "حسین محمدی" not in hits[:2]
    assert "علی رضایی" in search(reader, "برنامه‌نويس ارشد بك‌اند")[:3]
    devops = search(reader, "devops kubernetes remote")
    assert "مریم صادقی" in devops[:3]
    rejected = owner.speaking("fa").api.post("/v1/search", json={"query": "برنامه نویس خانم مجرد"})
    assert rejected.status_code == 422
    assert rejected.json()["type"].endswith("/sensitive-filter-rejected")
    assert rejected.json()["title"] == "فیلتر بر اساس ویژگی حساس مجاز نیست"
