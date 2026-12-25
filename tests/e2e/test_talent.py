import secrets
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
from actors import Persona, eventually, idem, join, sign_up
from stack import Stack

from ahanroba_common.normalize import to_fa_digits


def person(
    name: str = "Sara Rezaei", basis: str = "candidate_submitted", **extra: Any
) -> dict[str, Any]:
    tag = secrets.token_hex(3)
    return {
        "name_en": name,
        "headline": "Backend developer",
        "city": "Tehran",
        "experience_years": 6,
        "skills": ["Python", "Django", "postgres"],
        "contacts": [
            {"type": "email", "value": f"sara.{tag}@example.com"},
            {"type": "phone", "value": f"0912 345 {secrets.randbelow(9000) + 1000}"},
        ],
        "provenance": {
            "source_type": "cv_upload",
            "lawful_basis": basis,
            "collected_at": (datetime.now(UTC) - timedelta(days=40)).isoformat(),
            "evidence_ref": "careers-page-2026",
        },
        **extra,
    }


def recruiter(stack: Stack) -> Persona:
    return sign_up(stack, name="Negar Karimi", org=f"Talent Agency {secrets.token_hex(2)}").login()


def test_health_and_problem_details(stack: Stack) -> None:
    assert httpx.get(f"{stack.api}/livez").json() == {"status": "ok"}
    ready = httpx.get(f"{stack.api}/readyz").json()
    assert ready["postgres"] == "ok"
    assert ready["valkey"] == "ok"
    resp = httpx.get(f"{stack.api}/v1/talent")
    assert resp.status_code == 401
    assert resp.headers["content-type"].startswith("application/problem+json")
    assert resp.json()["type"] == "https://ahanroba.resana.ai/problems/unauthenticated"
    assert resp.json()["title"] == "Authentication required"
    persian = httpx.get(f"{stack.api}/v1/talent", headers={"Accept-Language": "fa-IR,fa;q=0.9"})
    assert persian.json()["title"] == "ورود لازم است"
    assert resp.headers["x-content-type-options"] == "nosniff"
    assert resp.headers["x-request-id"]
    forged = httpx.get(
        f"{stack.api}/v1/talent",
        headers={"Authorization": "Bearer not-a-token", "X-Resana-Org": "org_x"},
    )
    assert forged.status_code == 401


def test_unknown_ids_of_any_length_are_not_found(stack: Stack) -> None:
    owner = sign_up(stack, name="Long Ids", org=f"Ids {secrets.token_hex(2)}").login()
    long_id = "Ω≈ç" * 120
    for path in (
        f"/v1/approvals/{long_id}/decision",
        f"/v1/talent/tal_{long_id}/send-to-kadr",
    ):
        resp = owner.api.post(path, json={"decision": "approved"}, headers=idem())
        assert resp.status_code in {404, 422}, (path, resp.status_code, resp.text[:300])
    search = owner.api.get("/v1/search/srch_%13..%2F..%2Fadmin")
    assert search.status_code in {404, 422}, search.text[:300]


def test_the_record_shows_the_newest_evidence_and_pages_the_rest(stack: Stack) -> None:
    owner = recruiter(stack)
    talent = owner.post("/v1/talent", person())["id"]
    refs = [f"careers-inbox/{n:02d}" for n in range(22)]
    for ref in refs:
        owner.post(
            f"/v1/talent/{talent}/provenance",
            {"lawful_basis": "applied_to_org", "evidence_ref": ref},
        )
    detail = owner.get(f"/v1/talent/{talent}")
    assert detail["provenance_total"] == 23
    assert [p["evidence_ref"] for p in detail["provenance"]] == refs[::-1][:20]
    pages, cursor = [], None
    while True:
        page = owner.get(f"/v1/talent/{talent}/provenance", limit=10, cursor=cursor)
        pages.append(page["items"])
        cursor = page["next_cursor"]
        if not cursor:
            break
    assert [len(p) for p in pages] == [10, 10, 3]
    ledger = [p["evidence_ref"] for page in pages for p in page]
    assert ledger == [*refs[::-1], "careers-page-2026"]


def test_create_read_and_reveal_contacts(stack: Stack) -> None:
    owner = recruiter(stack)
    body = person()
    resp = owner.api.post("/v1/talent", json=body, headers=idem())
    assert resp.status_code == 201, resp.text
    created = resp.json()
    assert resp.headers["location"].endswith(created["id"])
    assert created["contactability"] == {"email": "allowed", "sms": "allowed"}
    email = body["contacts"][0]["value"]
    assert email not in resp.text
    assert any(c["masked"].startswith("s•••@") for c in created["contact_points"])
    detail = owner.api.get(f"/v1/talent/{created['id']}")
    assert detail.headers["etag"] == '"1"'
    assert detail.json()["provenance"][0]["lawful_basis"] == "candidate_submitted"
    assert "ratelimit-remaining" in detail.headers
    contacts = owner.get(f"/v1/talent/{created['id']}/contacts")
    assert email in {c["value"] for c in contacts["items"]}
    assert ("contacts.revealed",) in stack.sql(
        "select action from audit_log where target = $1", created["id"]
    )
    assert [i["id"] for i in owner.get("/v1/talent")["items"]] == [created["id"]]
    assert detail.json()["display_name"] == "Sara Rezaei"


def test_unknown_basis_is_blocked_and_provenance_required(stack: Stack) -> None:
    owner = recruiter(stack)
    talent = owner.post("/v1/talent", person(basis="unknown"))
    assert set(talent["contactability"].values()) == {"blocked"}
    reasons = owner.get(f"/v1/talent/{talent['id']}/contactability")
    assert {r["reason"] for r in reasons} == {"unknown_basis"}
    tasks = owner.get("/v1/tasks", status="open")["items"]
    assert any(t["kind"] == "review_unknown" and t["talent_id"] == talent["id"] for t in tasks)
    body = person()
    body.pop("provenance")
    missing = owner.api.post("/v1/talent", json=body, headers=idem())
    assert missing.status_code == 422
    assert ["body", "provenance"] in [e["loc"] for e in missing.json()["errors"]]


def test_tenant_isolation(stack: Stack) -> None:
    negareh = recruiter(stack)
    created = negareh.post("/v1/talent", person())
    atlas = recruiter(stack)
    assert atlas.api.get(f"/v1/talent/{created['id']}").status_code == 404
    assert atlas.get("/v1/talent")["items"] == []
    outsider = httpx.get(
        f"{stack.api}/v1/talent",
        headers={"Authorization": f"Bearer {atlas.token}", "X-Resana-Org": negareh.org_id},
    )
    assert outsider.status_code == 403


def test_idempotency_and_preconditions(stack: Stack) -> None:
    owner = recruiter(stack)
    key = {"Idempotency-Key": secrets.token_hex(16)}
    body = person()
    first = owner.api.post("/v1/talent", json=body, headers=key)
    second = owner.api.post("/v1/talent", json=body, headers=key)
    assert second.status_code == first.status_code == 201
    assert second.headers["idempotent-replayed"] == "true"
    assert second.json()["id"] == first.json()["id"]
    reused = owner.api.post("/v1/talent", json=person(name="Someone Else"), headers=key)
    assert reused.status_code == 422
    assert reused.json()["type"].endswith("/idempotency-key-reused")
    assert owner.api.post("/v1/talent", json=person()).status_code == 400
    url = f"/v1/talent/{first.json()['id']}"
    assert owner.api.patch(url, json={"headline": "x"}).status_code == 428
    assert (
        owner.api.patch(url, json={"headline": "x"}, headers={"If-Match": '"9"'}).status_code == 412
    )
    ok = owner.api.patch(url, json={"headline": "Software architect"}, headers={"If-Match": '"1"'})
    assert ok.status_code == 200
    assert ok.headers["etag"] == '"2"'


def test_duplicate_contact_is_reported(stack: Stack) -> None:
    owner = recruiter(stack)
    body = person()
    first = owner.post("/v1/talent", body)
    again = owner.api.post("/v1/talent", json={**body, "name_en": "Sara R"}, headers=idem())
    assert again.status_code == 409
    assert again.json()["type"].endswith("/conflict")
    assert again.json()["title"] == "Conflict"
    assert again.json()["existing_talent_id"] == first["id"]
    assert len(owner.get("/v1/talent")["items"]) == 1


def test_notes_interactions_timeline_and_tasks(stack: Stack) -> None:
    owner = recruiter(stack)
    talent = owner.post("/v1/talent", person())
    note = owner.post(f"/v1/talent/{talent['id']}/notes", {"body": "The call went well"})
    assert note["body"] == "The call went well"
    due = (datetime.now(UTC) + timedelta(days=3)).isoformat()
    interaction = owner.post(
        f"/v1/talent/{talent['id']}/interactions",
        {
            "kind": "call",
            "occurred_at": datetime.now(UTC).isoformat(),
            "summary": "Phone screen",
            "next_task": {"due_at": due},
        },
    )
    assert interaction["task_id"]
    events = owner.get(f"/v1/talent/{talent['id']}/timeline")["items"]
    assert "call" in [e["kind"] for e in events]
    summaries = {e["kind"]: e["summary"] for e in events}
    assert summaries["call"] == "Phone screen"
    assert summaries["imported"] == "Created manually"
    tasks = owner.get("/v1/tasks", assignee=owner.user_id, status="open")["items"]
    assert any(t["id"] == interaction["task_id"] for t in tasks)


def test_do_not_contact_and_viewer_restrictions(stack: Stack) -> None:
    owner = recruiter(stack)
    talent = owner.post("/v1/talent", person())
    owner.post(f"/v1/talent/{talent['id']}/do-not-contact")
    reasons = owner.get(f"/v1/talent/{talent['id']}/contactability")
    assert {r["reason"] for r in reasons} == {"do_not_contact"}
    viewer = join(stack, owner, name="Mina Sadeghi", role="viewer")
    eventually(lambda: viewer.api.get("/v1/me").json().get("role") == "viewer", 30)
    assert viewer.api.get(f"/v1/talent/{talent['id']}/contacts").status_code == 403
    assert viewer.api.get(f"/v1/talent/{talent['id']}").status_code == 404
    pool = owner.post(
        "/v1/pools", {"name": "Shared", "visibility": "team", "shared_with_hiring_managers": True}
    )
    owner.post(f"/v1/pools/{pool['id']}/members", {"talent_refs": [talent["id"]]})
    shared = viewer.get(f"/v1/pools/{pool['id']}/members")
    assert [m["talent_ref"] for m in shared["items"]] == [talent["id"]]
    assert (
        viewer.api.post(
            f"/v1/talent/{talent['id']}/notes", json={"body": "x"}, headers=idem()
        ).status_code
        == 403
    )


def test_persian_name_and_persian_digit_contacts_are_normalised(stack: Stack) -> None:
    owner = recruiter(stack)
    tail = str(secrets.randbelow(9000) + 1000)
    body = person()
    body.pop("name_en")
    body["name_fa"] = "سارا رضایی"
    body["headline"] = "توسعه‌دهنده‌ی بک‌اند"
    body["city"] = "تهران"
    body["skills"] = ["پایتون", "جنگو"]
    body["contacts"] = [{"type": "phone", "value": to_fa_digits(f"0912 345 {tail}")}]
    created = owner.post("/v1/talent", body)
    assert created["display_name"] == "سارا رضایی"
    assert created["contactability"]["sms"] == "allowed"
    revealed = owner.get(f"/v1/talent/{created['id']}/contacts")["items"]
    assert [c["value"] for c in revealed] == [f"+98912345{tail}"]
    latin = person(name="Sara Rezaei")
    latin["contacts"] = [{"type": "phone", "value": f"+98 912 345 {tail}"}]
    persian_owner = owner.speaking("fa")
    duplicate = persian_owner.api.post("/v1/talent", json=latin, headers=idem())
    assert duplicate.status_code == 409
    assert duplicate.json()["existing_talent_id"] == created["id"]
    assert duplicate.json()["title"] == "تعارض"
    timeline = persian_owner.get(f"/v1/talent/{created['id']}/timeline")["items"]
    assert [e["summary"] for e in timeline if e["kind"] == "imported"] == ["Created manually"]
