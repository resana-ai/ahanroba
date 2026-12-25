import os
import secrets
import subprocess
import sys
from typing import Any

import httpx
from actors import Mailbox, Persona, eventually, idem, sign_up
from stack import Stack
from test_campaigns import person, pool_of, team
from test_jobs import notifications, service_token


def ops_member(stack: Stack, name: str, org_id: str) -> Persona:
    member = sign_up(stack, name=name, kind="candidate")
    granted = subprocess.run(
        [sys.executable, "-m", "resana_core", "grant-ops", member.email],
        env={**os.environ, **stack.env["core"]},
        capture_output=True,
        text=True,
        check=False,
    )
    assert granted.returncode == 0, granted.stderr
    member.org_id = org_id
    member.login()
    assert "ahanroba.ops:write" in member.scopes
    return member


def core_sequence(stack: Stack, org_id: str, campaign_id: str) -> dict[str, Any]:
    rows = stack.sql("select core_sequence_id from campaigns where id = $1", campaign_id)
    resp = httpx.get(
        f"{stack.core}/platform/v1/sequences/{rows[0][0]}",
        headers={
            "Authorization": f"Bearer {service_token(stack, 'ahanroba-api')}",
            "X-Resana-Org": org_id,
        },
    )
    assert resp.status_code == 200, resp.text
    sequence: dict[str, Any] = resp.json()
    return sequence


def test_suspension_stops_all_outreach_until_a_second_person_lifts_it(stack: Stack) -> None:
    owner, recruiter = team(stack)
    tag = secrets.token_hex(3)
    email = f"elham.{tag}@candidate.test"
    enrolled = recruiter.post("/v1/talent", person("Elham Sabouri", email))["id"]
    other = recruiter.post("/v1/talent", person("Arman Tavakoli", f"arman.{tag}@candidate.test"))[
        "id"
    ]
    cid = recruiter.post(
        "/v1/campaigns",
        {
            "name": f"Data {tag}",
            "role_title": "Data engineer",
            "audience": {"kind": "pool", "pool_id": pool_of(recruiter, [enrolled])},
        },
    )["id"]
    body = "Hi {{first_name}},\n{{provenance}}\n{{unsubscribe_url}}"
    steps = [
        {"channel": "email", "delay_days": 0, "subject": "Working together", "body": body},
        {"channel": "email", "delay_days": 5, "subject": "Following up", "body": body},
    ]
    assert recruiter.api.put(f"/v1/campaigns/{cid}/steps", json={"steps": steps}).status_code == 200
    launched = recruiter.post(f"/v1/campaigns/{cid}/launch", {})
    owner.post(f"/v1/approvals/{launched['approval_id']}/decision", {"decision": "approved"})
    Mailbox(stack).find(email, "Hi Elham", timeout=90)
    assert core_sequence(stack, owner.org_id, cid)["status"] == "active"

    first = ops_member(stack, "Mahsa Aminifar", owner.org_id)
    second = ops_member(stack, "Kamran Delavari", owner.org_id)
    assert isinstance(first.get("/v1/ops/abuse-signals"), list)
    path = f"/v1/ops/orgs/{owner.org_id}/outreach-suspension"
    reason = "Unusual complaint rate in the last 24 hours"
    not_ops = recruiter.api.post(path, json={"reason": reason}, headers=idem())
    assert not_ops.status_code == 403
    assert owner.api.get("/v1/ops/abuse-signals").status_code == 403

    suspended = first.post(path, {"reason": reason})
    assert suspended["status"] == "suspended"
    assert suspended["paused_campaigns"] == 1
    assert first.post(path, {"reason": reason})["status"] == "already_suspended"
    campaign = recruiter.get(f"/v1/campaigns/{cid}")
    assert campaign["status"] == "paused"
    assert campaign["pause_reason"] == "outreach_suspended"
    assert core_sequence(stack, owner.org_id, cid)["status"] == "paused"
    notice = eventually(
        lambda: next(iter(notifications(owner, "outreach_suspended")), None),
        30,
        1,
        "admins told why outreach stopped",
    )
    assert notice["title"] == "Resana trust & safety suspended your organization's outreach"
    assert notice["body"] == reason

    resumed = recruiter.api.post(f"/v1/campaigns/{cid}/resume", headers=idem())
    assert resumed.status_code == 423
    assert resumed.json()["type"].endswith("/outreach-suspended")
    assert resumed.json()["title"] == "Outreach is suspended by Resana trust & safety"
    direct = recruiter.api.post(
        f"/v1/talent/{other}/messages",
        json={"channel": "email", "subject": "Hello", "body": "We have a new opening."},
        headers=idem(),
    )
    assert direct.status_code == 423
    fresh = recruiter.post(
        "/v1/campaigns",
        {
            "name": f"Other {tag}",
            "audience": {"kind": "pool", "pool_id": pool_of(recruiter, [other])},
        },
    )["id"]
    blocked = recruiter.api.post(f"/v1/campaigns/{fresh}/launch", json={}, headers=idem())
    assert blocked.status_code == 423

    asked = first.api.delete(path)
    assert asked.status_code == 200, asked.text
    assert asked.json()["status"] == "awaiting_second_approver"
    alone = first.api.delete(path)
    assert alone.status_code == 409
    assert recruiter.api.post(f"/v1/campaigns/{cid}/resume", headers=idem()).status_code == 423
    lifted = second.api.delete(path)
    assert lifted.status_code == 200, lifted.text
    assert lifted.json()["status"] == "lifted"
    assert second.api.delete(path).status_code == 404
    lifted_notices = notifications(owner, "outreach_lifted")
    assert [n["title"] for n in lifted_notices] == ["Your organization's outreach is allowed again"]
    assert lifted_notices[0]["body"] == "You can resume your paused campaigns."

    back = recruiter.post(f"/v1/campaigns/{cid}/resume", {})
    assert back["status"] == "running"
    assert core_sequence(stack, owner.org_id, cid)["status"] == "active"
    actions = {
        row[0]
        for row in stack.sql(
            "select action from audit_log where tenant_id = $1 and action like 'ops.%'",
            owner.org_id,
        )
    }
    assert actions == {"ops.outreach_suspended", "ops.outreach_lifted"}
