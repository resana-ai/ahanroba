import secrets
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from actors import Persona, eventually, sign_up, upload_import, wait_import
from cvs import EN_CVS, FA_CVS, make_docx, make_pdf
from stack import Stack
from test_campaigns import notifications_of, open_window
from test_import_search import fresh_date
from test_jobs import run_job

DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
BASIS = {
    "lawful_basis": "candidate_submitted",
    "source_type": "cv_upload",
    "source_description": "CVs sent to the careers inbox",
}


def fresh_bank(owner: Persona) -> None:
    files: dict[str, tuple[bytes, str]] = {
        f"en_{i}.pdf": (make_pdf(fresh_date(lines)), "application/pdf")
        for i, lines in enumerate(EN_CVS)
    }
    persian = [
        [("تاریخ: ۱۴۰۵/۰۳/۱۵" if line.startswith("تاریخ:") else line) for line in lines]
        for lines in FA_CVS
    ]
    files.update({f"fa_{i}.docx": (make_docx(lines), DOCX) for i, lines in enumerate(persian)})
    batch = upload_import(owner, "Fresh CV bank", files, BASIS)
    wait_import(owner, str(batch["id"]), {"ready_to_commit"})
    owner.post(f"/v1/imports/{batch['id']}/commit")
    wait_import(owner, str(batch["id"]), {"committed"})


@pytest.mark.ai
def test_mission_to_shortlist_to_campaign(stack: Stack) -> None:
    owner = sign_up(stack, name="Negar Karimi", org=f"Talent Agency {secrets.token_hex(2)}").login()
    open_window(owner)
    fresh_bank(owner)
    eventually(
        lambda: (
            len(
                owner.api.post("/v1/search", json={"query": "Go backend", "scope": "own"}).json()[
                    "own"
                ]["items"]
            )
            >= 2
        ),
        120,
        2,
        "bank indexed",
    )
    for biased_brief in (
        "Go developer, preferably male and under 30",
        "برنامه‌نویس Go، ترجیحاً آقا و زیر ۳۰ سال",
    ):
        biased = owner.api.post(
            "/v1/missions",
            json={"title": "x", "brief": biased_brief, "target_count": 10, "sources": ["own"]},
            headers={"Idempotency-Key": secrets.token_hex(8)},
        )
        assert biased.status_code == 422, biased_brief
        assert biased.json()["type"].endswith("/sensitive-filter-rejected")
    title = "Go backend engineer"
    mission = owner.post(
        "/v1/missions",
        {
            "title": title,
            "brief": "We need a senior Go backend engineer in Tehran who has worked with Kubernetes and PostgreSQL and has built payment systems.",
            "must_have": ["Go", "At least 5 years of experience"],
            "nice_to_have": ["Kubernetes"],
            "target_count": 10,
            "sources": ["own"],
        },
    )

    def briefed() -> dict[str, Any] | None:
        current: dict[str, Any] = owner.get(f"/v1/missions/{mission['id']}")
        assert current["status"] != "paused", current
        return current if current["status"] == "brief_pending" else None

    current = eventually(briefed, 120, 1, "mission brief ready")
    preview = current["brief_preview"]
    assert preview["queries"]
    requirement_text = " ".join(r["text"] for r in preview["requirements"])
    assert "Go" in requirement_text
    assert "rejected_requirements" in preview
    brief_notice = eventually(
        lambda: next(iter(notifications_of(owner, "mission_brief")), None),
        30,
        1,
        "brief review notification",
    )
    assert brief_notice["title"] == f"The agent's brief for “{title}” is ready for review"
    owner.post(f"/v1/missions/{mission['id']}/brief/confirm", {})

    def finished() -> dict[str, Any] | None:
        state: dict[str, Any] = owner.get(f"/v1/missions/{mission['id']}")
        assert state["status"] not in {"paused", "cancelled"}, state
        return state if state["status"] in {"shortlist_ready", "budget_exhausted"} else None

    done = eventually(finished, 600, 3, "mission finished")
    assert done["progress"]["assessed"] >= 1
    shortlist = owner.get(f"/v1/missions/{mission['id']}/shortlist")["items"]
    assert shortlist
    top = shortlist[0]
    assert top["evidence"]
    assert top["reasons"]
    assert top["draft_message"]
    assert "@" not in top["draft_message"]
    assert all(
        i["contactability"].get("email") == "allowed" for i in shortlist if i["source"] == "own"
    )
    names = [i["display_name"] for i in shortlist]
    assert {"Reza Ahmadi", "Daniel Novak", "علی رضایی"} & set(names), names
    assert names[0] not in {"Emma Clarke", "Sara Moradi", "زهرا کاظمی"}, names
    ready = eventually(
        lambda: next(iter(notifications_of(owner, "shortlist_ready")), None),
        30,
        1,
        "shortlist notification",
    )
    assert ready["title"].startswith(f"The shortlist for “{title}” is ready (")
    assert ready["title"].endswith(" people)")
    own = [i for i in shortlist if i["source"] == "own"][:2]
    for item in own:
        owner.post(
            f"/v1/missions/{mission['id']}/shortlist/{item['id']}/decision",
            {"decision": "approved"},
        )
    campaign = owner.post(f"/v1/missions/{mission['id']}/campaign")
    assert campaign["name"] == f"Campaign: {title}"
    assert campaign["locale"] == "en"
    launch = owner.post(f"/v1/campaigns/{campaign['id']}/launch", {})
    assert launch["status"] == "pending_approval"
    assert launch["audience"]["included"] == len(own)

    # The run, its ledger and both approvals live in Resana Core.
    run_ref = done["agent_run_ref"]
    assert stack.core_sql("select status from agent_runs where id = $1", run_ref) == [
        ("succeeded",)
    ]
    steps = [
        r[0]
        for r in stack.core_sql(
            "select entry->>'action' from agent_ledger where run_id = $1 order by at, id",
            run_ref,
        )
    ]
    assert "brief_ready" in steps, steps
    assert done["status"] in steps, steps
    assert stack.core_sql(
        "select kind, status from approvals where subject_ref = $1 order by created_at",
        mission["id"],
    ) == [("mission_brief", "approved"), ("shortlist_review", "pending")]


@pytest.mark.ai
def test_mission_paused_by_an_outage_resumes_by_itself(stack: Stack) -> None:
    owner = sign_up(stack, name="Negar Karimi", org=f"Talent Agency {secrets.token_hex(2)}").login()
    mission = owner.post(
        "/v1/missions",
        {
            "title": "Data analyst",
            "brief": "We are looking for a data analyst with SQL and Python in Isfahan.",
            "must_have": ["SQL"],
            "target_count": 10,
            "sources": ["own"],
        },
    )
    path = f"/v1/missions/{mission['id']}"
    eventually(lambda: owner.get(path)["status"] == "brief_pending", 120, 1, "first plan")
    stack.sql(
        "update sourcing_missions set status = 'paused', status_reason = 'ai_unavailable',"
        " brief_preview = null, updated_at = $2 where id = $1",
        mission["id"],
        datetime.now(UTC) - timedelta(minutes=10),
    )
    paused = owner.get(path)
    assert (paused["status"], paused["status_reason"]) == ("paused", "ai_unavailable")
    assert paused["retry_mode"] == "plan"
    assert run_job(stack, "mission_resume")["queued"] >= 1

    def replanned() -> dict[str, Any] | None:
        current: dict[str, Any] = owner.get(path)
        return current if current["status"] == "brief_pending" else None

    current = eventually(replanned, 120, 1, "mission planned again after the outage")
    assert current["retry_mode"] is None
    assert current["status_reason"] is None
    assert current["brief_preview"]["queries"]
    assert run_job(stack, "mission_resume")["queued"] == 0


def test_a_mission_runs_as_a_core_agent_run_that_cancelling_ends(stack: Stack) -> None:
    """With a model the brief waits for approval; without one the mission pauses. Either way
    the run, its ledger and its approval live in Resana Core."""
    owner = sign_up(stack, name="Negar Karimi", org=f"Talent Agency {secrets.token_hex(2)}").login()
    mission = owner.post(
        "/v1/missions",
        {
            "title": "Site reliability engineer",
            "brief": "An SRE in Tehran who has run Kubernetes and PostgreSQL in production.",
            "must_have": ["Kubernetes"],
            "target_count": 10,
            "sources": ["own"],
        },
    )
    path = f"/v1/missions/{mission['id']}"

    def settled() -> dict[str, Any] | None:
        current: dict[str, Any] = owner.get(path)
        return current if current["status"] in {"brief_pending", "paused"} else None

    state = eventually(settled, 120, 1, "mission planned or paused")
    run_ref = state["agent_run_ref"]
    assert run_ref
    if state["status"] == "paused":
        assert state["status_reason"] == "ai_unavailable"
    expected = "awaiting_approval" if state["status"] == "brief_pending" else "running"
    assert stack.core_sql(
        "select status, kind, subject_ref from agent_runs where id = $1", run_ref
    ) == [(expected, "sourcing_mission", mission["id"])]

    owner.post(f"{path}/cancel")
    assert owner.get(path)["status"] == "cancelled"
    eventually(
        lambda: (
            stack.core_sql("select status from agent_runs where id = $1", run_ref)
            == [("cancelled",)]
        ),
        60,
        1,
        "Core run cancelled",
    )
    steps = eventually(
        lambda: (
            rows
            if "cancelled"
            in (
                rows := [
                    r[0]
                    for r in stack.core_sql(
                        "select entry->>'action' from agent_ledger where run_id = $1", run_ref
                    )
                ]
            )
            else None
        ),
        60,
        1,
        "ledger synced",
    )
    assert ("brief_ready" if state["status"] == "brief_pending" else "paused") in steps
    if state["status"] == "brief_pending":
        assert stack.core_sql(
            "select kind, status from approvals where subject_ref = $1", mission["id"]
        ) == [("mission_brief", "rejected")]
