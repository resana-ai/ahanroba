import secrets
from datetime import UTC, datetime, timedelta
from typing import Any

from actors import sign_up
from stack import Stack


def record(name: str, email: str, *, basis: str, days_ago: int) -> dict[str, Any]:
    return {
        "name_en": name,
        "headline": "Data analyst",
        "contacts": [{"type": "email", "value": email}],
        "provenance": {
            "source_type": "cv_upload",
            "lawful_basis": basis,
            "collected_at": (datetime.now(UTC) - timedelta(days=days_ago)).isoformat(),
            "evidence_ref": "careers-inbox",
        },
    }


def test_unknown_queue_evidence_and_re_permission(stack: Stack) -> None:
    owner = sign_up(stack, name="Mahtab", org=f"Talent Agency {secrets.token_hex(2)}").login()
    tag = secrets.token_hex(3)
    unknown = owner.post(
        "/v1/talent",
        record("Navid Bahrami", f"u.{tag}@candidate.test", basis="unknown", days_ago=30),
    )["id"]
    aging = owner.post(
        "/v1/talent",
        record(
            "Parvin Ghadimi", f"o.{tag}@candidate.test", basis="candidate_submitted", days_ago=700
        ),
    )["id"]
    summary = owner.get("/v1/compliance/summary")
    assert summary["unknown_basis"] == 1
    assert summary["near_retention"] == 1
    assert [t["id"] for t in owner.get("/v1/compliance/unknown")] == [unknown]
    states = {s["channel"]: s["state"] for s in owner.get(f"/v1/talent/{unknown}/contactability")}
    assert states["email"] == "blocked"
    rejected = owner.api.post(
        f"/v1/talent/{unknown}/provenance",
        json={"lawful_basis": "unknown", "evidence_ref": "nothing"},
        headers={"Idempotency-Key": secrets.token_hex(8)},
    )
    assert rejected.status_code == 422
    fixed = owner.post(
        f"/v1/talent/{unknown}/provenance",
        {
            "lawful_basis": "candidate_submitted",
            "source_type": "cv_upload",
            "evidence_ref": "careers-inbox/2024-03-02",
            "description": "Found the person's own application email",
        },
    )
    assert fixed["primary_basis"] == "candidate_submitted"
    timeline = owner.get(f"/v1/talent/{unknown}/timeline")["items"]
    assert "Lawful-basis evidence added" in [e["summary"] for e in timeline]
    assert owner.get("/v1/compliance/unknown") == []
    states = {s["channel"]: s["state"] for s in owner.get(f"/v1/talent/{unknown}/contactability")}
    assert states["email"] == "allowed"
    due = [t["id"] for t in owner.get("/v1/compliance/retention")]
    assert aging in due
    campaign = owner.post("/v1/compliance/re-permission")
    assert campaign["goal"] == "re_permission"
    assert campaign["name"].startswith("Re-permission — ")
    assert campaign["locale"] == "en"
    preview = owner.post(f"/v1/campaigns/{campaign['id']}/preview")
    assert preview["audience"]["included"] == 1
    sample = preview["samples"][0]
    assert sample["subject"].startswith("Would you like ")
    assert sample["subject"].endswith(" to keep your details?")
    assert sample["body"].startswith("Hi Parvin,")
