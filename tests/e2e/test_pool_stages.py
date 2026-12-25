import secrets
from typing import Any

from actors import Mailbox, Persona, eventually, join, reply_by_email
from stack import Stack
from test_campaigns import person, pool_of, team, timeline_summaries, update_settings


def member(persona: Persona, pool_id: str, ref: str) -> dict[str, Any]:
    items = persona.get(f"/v1/pools/{pool_id}/members", limit=100)["items"]
    return next(m for m in items if m["talent_ref"] == ref)


def test_outreach_moves_people_through_pool_stages(stack: Stack) -> None:
    owner, recruiter = team(stack)
    update_settings(owner, {"kadr_enabled": True})
    email = f"leila.{secrets.token_hex(3)}@candidate.test"
    leila = recruiter.post("/v1/talent", person("Leila Rahimi", email))["id"]
    omid = recruiter.post(
        "/v1/talent", person("Omid Sadeghi", f"omid.{secrets.token_hex(3)}@candidate.test")
    )["id"]
    board = pool_of(recruiter, [leila, omid], name="Platform team")
    assert recruiter.get(f"/v1/pools/{board}")["stage_counts"] == {"new": 2}

    moved = recruiter.post(
        f"/v1/pools/{board}/members/stage",
        {"talent_refs": [omid, "tal_00000000000000000000000000"], "stage": "interested"},
    )
    assert moved["moved"] == [omid]
    assert moved["skipped"] == [{"ref": "tal_00000000000000000000000000", "reason": "not_member"}]
    again = recruiter.post(
        f"/v1/pools/{board}/members/stage", {"talent_refs": [omid], "stage": "interested"}
    )
    assert again["skipped"] == [{"ref": omid, "reason": "unchanged"}]
    by_hand = member(recruiter, board, omid)
    assert by_hand["stage_changed_by"] == recruiter.user_id
    assert by_hand["stage_reason"] == "manual"
    assert recruiter.get(f"/v1/pools/{board}")["stage_counts"] == {"new": 1, "interested": 1}
    assert "Platform team: Interested" in timeline_summaries(recruiter, omid, "pool_stage")

    outreach = pool_of(recruiter, [leila], name="Outreach")
    campaign = recruiter.post(
        "/v1/campaigns",
        {"name": "Platform roles", "audience": {"kind": "pool", "pool_id": outreach}},
    )
    launched = recruiter.post(f"/v1/campaigns/{campaign['id']}/launch", {})
    owner.post(f"/v1/approvals/{launched['approval_id']}/decision", {"decision": "approved"})
    message = Mailbox(stack).find(email, "Hi Leila", timeout=90)
    eventually(
        lambda: member(recruiter, board, leila)["stage"] == "contacted",
        60,
        1,
        "a delivered message moves new people to contacted in every pool",
    )
    assert member(recruiter, outreach, leila)["stage"] == "contacted"

    reply_by_email(stack, message, "Please unsubscribe me, I am not looking.")
    eventually(
        lambda: member(recruiter, board, leila)["stage"] == "not_a_fit",
        60,
        1,
        "an unsubscribe reply closes the person in every pool",
    )
    closed = member(recruiter, outreach, leila)
    assert closed["stage"] == "not_a_fit"
    assert closed["stage_reason"] == "reply:unsubscribe"
    assert closed["stage_changed_by"] is None
    assert set(timeline_summaries(recruiter, leila, "pool_stage")) == {
        "Outreach: Contacted",
        "Outreach: Not a fit",
        "Platform team: Contacted",
        "Platform team: Not a fit",
    }

    recruiter.post(f"/v1/talent/{omid}/send-to-kadr", {})
    handed = recruiter.get(f"/v1/pools/{board}/members", stage="handed_off")["items"]
    assert [m["talent_ref"] for m in handed] == [omid]
    assert handed[0]["stage_reason"] == "kadr"
    assert recruiter.get(f"/v1/pools/{board}")["stage_counts"] == {
        "handed_off": 1,
        "not_a_fit": 1,
    }

    report = recruiter.get("/v1/reports/pools")
    steps = ("added", "contacted", "replied", "interested", "handed_off", "not_a_fit")
    rows = {r["name"]: tuple(r[k] for k in steps) for r in report["items"]}
    assert rows == {"Platform team": (2, 2, 2, 1, 1, 1), "Outreach": (1, 1, 1, 0, 0, 1)}
    assert tuple(report["totals"][k] for k in steps) == (3, 3, 3, 1, 1, 2)
    assert report["totals"]["reply_rate"] == 1.0


def test_people_who_only_view_pools_cannot_move_them(stack: Stack) -> None:
    owner, recruiter = team(stack)
    talent = recruiter.post(
        "/v1/talent", person("Sima Bagheri", f"sima.{secrets.token_hex(3)}@candidate.test")
    )["id"]
    pool = pool_of(recruiter, [talent], name="Shared with managers")
    recruiter.api.patch(
        f"/v1/pools/{pool}",
        json={"visibility": "team", "shared_with_hiring_managers": True},
        headers={"If-Match": recruiter.api.get(f"/v1/pools/{pool}").headers["etag"]},
    )
    manager = join(stack, owner, name="Reza Hosseini", role="hiring_manager")
    eventually(lambda: manager.api.get("/v1/me").json().get("role") == "hiring_manager", 30)
    assert manager.get(f"/v1/pools/{pool}")["stage_counts"] == {"new": 1}
    denied = manager.api.post(
        f"/v1/pools/{pool}/members/stage",
        json={"talent_refs": [talent], "stage": "interested"},
        headers={"Idempotency-Key": secrets.token_hex(8)},
    )
    assert denied.status_code == 403
