import secrets
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
from actors import Persona, join, sign_up
from stack import Stack

from ahanroba_api.mcp.catalog import CATALOG

MCP_HEADERS = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json"}


def rpc(
    stack: Stack, persona: Persona | None, method: str, params: dict[str, Any]
) -> dict[str, Any]:
    headers = dict(MCP_HEADERS)
    if persona is not None:
        headers["Authorization"] = f"Bearer {persona.token}"
        headers["X-Resana-Org"] = persona.org_id
    resp = httpx.post(
        f"{stack.api}/mcp",
        json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
        headers=headers,
        timeout=120,
    )
    assert resp.status_code == 200, resp.text
    body: dict[str, Any] = resp.json()
    return body


def call(
    stack: Stack, persona: Persona | None, tool: str, arguments: dict[str, Any]
) -> dict[str, Any]:
    result: dict[str, Any] = rpc(
        stack, persona, "tools/call", {"name": tool, "arguments": arguments}
    )["result"]
    return result


def test_mcp_tools_act_as_the_signed_in_user(stack: Stack) -> None:
    owner = sign_up(stack, name="Roya", org=f"Talent Agency {secrets.token_hex(2)}").login()
    init = rpc(
        stack,
        owner,
        "initialize",
        {
            "protocolVersion": "2025-06-18",
            "capabilities": {},
            "clientInfo": {"name": "e2e", "version": "1"},
        },
    )
    assert init["result"]["serverInfo"]["name"] == "ahanroba"
    tools = {t["name"]: t for t in rpc(stack, owner, "tools/list", {})["result"]["tools"]}
    assert set(tools) == set(CATALOG)
    assert len(tools) == 68
    for name, (tool_class, scope) in CATALOG.items():
        assert scope.startswith("ahanroba."), name
        assert tools[name]["annotations"]["readOnlyHint"] is (tool_class == "read"), name
        assert tools[name]["annotations"]["openWorldHint"] is (tool_class == "outward"), name
        assert len(tools[name]["description"]) > 40, name
    assert [n for n, (tool_class, _) in CATALOG.items() if tool_class == "outward"] == [
        "start_campaign"
    ]
    email = f"roya.{secrets.token_hex(3)}@candidate.test"
    talent = owner.post(
        "/v1/talent",
        {
            "name_en": "Roya Hosseini",
            "headline": "Data analyst",
            "skills": ["python", "sql"],
            "experience_years": 4,
            "contacts": [
                {"type": "email", "value": email},
                {"type": "phone", "value": "09125556677"},
            ],
            "provenance": {
                "source_type": "cv_upload",
                "lawful_basis": "candidate_submitted",
                "collected_at": (datetime.now(UTC) - timedelta(days=20)).isoformat(),
                "evidence_ref": "inbox",
            },
        },
    )
    got = call(
        stack,
        owner,
        "get_talent",
        {
            "talent_id": talent["id"],
            "include": ["provenance", "contactability", "pools", "timeline"],
        },
    )
    assert not got.get("isError"), got
    assert email not in str(got)
    assert "5556677" not in str(got)
    assert {c["channel"] for c in got["structuredContent"]["contactability"]} == {"email", "sms"}
    added = call(
        stack,
        owner,
        "add_to_pool",
        {"pool_name": "MCP", "talent_refs": [talent["id"], "tal_missing"]},
    )
    assert added["structuredContent"]["added"] == [talent["id"]]
    assert added["structuredContent"]["skipped"] == [{"ref": "tal_missing", "reason": "not_found"}]
    pool_id = added["structuredContent"]["pool_id"]
    staged = call(
        stack,
        owner,
        "set_pool_stage",
        {"pool_id": pool_id, "talent_refs": [talent["id"]], "stage": "interested"},
    )
    assert staged["structuredContent"]["moved"] == [talent["id"]]
    assert owner.get(f"/v1/pools/{pool_id}")["stage_counts"] == {"interested": 1}
    logged = call(
        stack,
        owner,
        "log_interaction",
        {
            "talent_id": talent["id"],
            "kind": "call",
            "occurred_at": datetime.now(UTC).isoformat(),
            "summary": "First call",
        },
    )
    assert logged["structuredContent"]["timeline_event_id"]
    cid = owner.post(
        "/v1/campaigns",
        {
            "name": "mcp",
            "audience": {"kind": "pool", "pool_id": added["structuredContent"]["pool_id"]},
        },
    )["id"]
    started = call(
        stack, owner, "start_campaign", {"campaign_id": cid, "note_for_approver": "From MCP"}
    )
    assert started["structuredContent"]["status"] == "pending_approval"
    stranger = sign_up(stack, name="Stranger", org="Other Agency").login()
    stranger.org_id = owner.org_id
    assert call(stack, stranger, "get_talent", {"talent_id": talent["id"]})["isError"]
    assert call(stack, None, "get_talent", {"talent_id": talent["id"]})["isError"]
    audit = [
        a
        for (a,) in stack.sql(
            "select action from audit_log where action like 'mcp.%' and tenant_id = $1 order by at",
            owner.org_id,
        )
    ]
    assert audit == [
        "mcp.get_talent",
        "mcp.add_to_pool",
        "mcp.set_pool_stage",
        "mcp.log_interaction",
        "mcp.start_campaign",
    ]


def ok(stack: Stack, persona: Persona, tool: str, **arguments: Any) -> dict[str, Any]:
    result = call(stack, persona, tool, arguments)
    assert not result.get("isError"), (tool, result)
    data: dict[str, Any] = result["structuredContent"]
    return data


def refused(stack: Stack, persona: Persona, tool: str, **arguments: Any) -> str:
    result = call(stack, persona, tool, arguments)
    assert result.get("isError"), (tool, result)
    return str(result["content"][0]["text"])


def test_mcp_covers_pools_tasks_campaigns_and_reports_without_contact_values(
    stack: Stack,
) -> None:
    owner = sign_up(stack, name="Niloofar", org=f"Sourcing Desk {secrets.token_hex(2)}").login()
    email = f"kaveh.{secrets.token_hex(3)}@candidate.test"
    talent = owner.post(
        "/v1/talent",
        {
            "name_en": "Kaveh Moradi",
            "headline": "Backend engineer",
            "skills": ["python", "postgresql"],
            "experience_years": 6,
            "contacts": [
                {"type": "email", "value": email},
                {"type": "phone", "value": "09127778899"},
            ],
            "provenance": {
                "source_type": "cv_upload",
                "lawful_basis": "candidate_submitted",
                "collected_at": (datetime.now(UTC) - timedelta(days=10)).isoformat(),
                "evidence_ref": "inbox",
            },
        },
    )
    talent_id = talent["id"]

    pool = ok(stack, owner, "create_pool", name="  Backend bench ", description="Warm leads")
    assert pool["name"] == "Backend bench"
    assert pool["visibility"] == "private"
    assert pool["pool_url"].endswith(f"/pools/{pool['pool_id']}")
    assert "validation-error" in refused(stack, owner, "create_pool", name="   ")
    ok(stack, owner, "add_to_pool", pool_id=pool["pool_id"], talent_refs=[talent_id])
    listed = ok(stack, owner, "list_pools")
    mine = next(p for p in listed["items"] if p["pool_id"] == pool["pool_id"])
    assert mine["members"] == 1
    assert mine["mine"] is True
    assert sum(mine["by_stage"].values()) == 1
    members = ok(stack, owner, "list_pool_members", pool_id=pool["pool_id"])
    [member] = members["items"]
    assert member["talent_ref"] == talent_id
    assert member["display_name"] == "Kaveh Moradi"
    assert member["headline"] == "Backend engineer"
    assert set(member["contactability"]) == {"email", "sms"}
    ok(
        stack,
        owner,
        "set_pool_stage",
        pool_id=pool["pool_id"],
        talent_refs=[talent_id],
        stage="interested",
    )
    assert (
        len(
            ok(stack, owner, "list_pool_members", pool_id=pool["pool_id"], stage="interested")[
                "items"
            ]
        )
        == 1
    )
    assert (
        ok(stack, owner, "list_pool_members", pool_id=pool["pool_id"], stage="contacted")["items"]
        == []
    )
    assert "not-found" in refused(stack, owner, "list_pool_members", pool_id="pool_missing")

    note = ok(stack, owner, "add_note", talent_id=talent_id, body="Prefers remote work")
    assert note["note_id"]
    assert [n["body"] for n in owner.get(f"/v1/talent/{talent_id}/notes")] == [
        "Prefers remote work"
    ]
    due = (datetime.now(UTC) + timedelta(days=1)).isoformat()
    task = ok(
        stack,
        owner,
        "create_task",
        title="Call Kaveh about the platform role",
        talent_id=talent_id,
        kind="call",
        due_at=due,
    )
    assert task["status"] == "open"
    assert task["assignee_id"] == owner.user_id
    open_tasks = ok(stack, owner, "list_tasks")
    [waiting] = [t for t in open_tasks["items"] if t["task_id"] == task["task_id"]]
    assert waiting["talent_name"] == "Kaveh Moradi"
    assert waiting["kind"] == "call"
    assert waiting["overdue"] is False
    assert ok(stack, owner, "list_tasks", due="overdue")["items"] == []
    done = ok(stack, owner, "complete_task", task_id=task["task_id"])
    assert done == {"task_id": task["task_id"], "status": "done"}
    assert task["task_id"] not in {t["task_id"] for t in ok(stack, owner, "list_tasks")["items"]}
    assert task["task_id"] in {
        t["task_id"] for t in ok(stack, owner, "list_tasks", status="done")["items"]
    }
    assert "not-found" in refused(stack, owner, "complete_task", task_id="task_missing")
    assert "validation-error" in refused(
        stack, owner, "create_task", title="Nobody", talent_id="tal_missing"
    )
    assert "not-found" in refused(
        stack, owner, "create_task", title="Nobody", talent_id=f"{talent_id[:-6]}000000"
    )

    assert ok(stack, owner, "list_missions")["items"] == []
    assert "not-found" in refused(stack, owner, "get_mission", mission_id="mis_missing")
    assert ok(stack, owner, "list_saved_searches")["items"] == []
    assert ok(stack, owner, "list_replies")["items"] == []
    assert ok(stack, owner, "list_replies", reply_class="interested")["items"] == []
    templates = ok(stack, owner, "list_message_templates")
    assert all("body" not in t for t in templates["items"])

    campaign_id = owner.post(
        "/v1/campaigns",
        {"name": "Platform outreach", "audience": {"kind": "pool", "pool_id": pool["pool_id"]}},
    )["id"]
    drafts = ok(stack, owner, "list_campaigns", status="draft")
    [campaign] = [x for x in drafts["items"] if x["campaign_id"] == campaign_id]
    assert campaign["name"] == "Platform outreach"
    assert campaign["waiting_for_approval"] is False
    assert ok(stack, owner, "list_campaigns", status="running")["items"] == []
    stats = ok(stack, owner, "get_campaign_stats", campaign_id=campaign_id)
    assert stats["campaign_id"] == campaign_id
    assert isinstance(stats["totals"], dict)
    assert "invalid-state" in refused(stack, owner, "pause_campaign", campaign_id=campaign_id)
    assert "not-found" in refused(stack, owner, "get_campaign_stats", campaign_id="cmp_missing")

    pools_report = ok(stack, owner, "get_sourcing_report", kind="pools")
    assert pools_report["kind"] == "pools"
    sources = ok(
        stack,
        owner,
        "get_sourcing_report",
        kind="sources",
        date_from=(datetime.now(UTC) - timedelta(days=30)).isoformat(),
        date_to=datetime.now(UTC).isoformat(),
    )
    assert sources["kind"] == "sources"
    assert "validation-error" in refused(
        stack,
        owner,
        "get_sourcing_report",
        date_from=datetime.now(UTC).isoformat(),
        date_to=(datetime.now(UTC) - timedelta(days=1)).isoformat(),
    )
    compliance = ok(stack, owner, "get_compliance_summary")
    assert compliance
    usage = ok(stack, owner, "get_usage")
    assert usage

    assert "kadr-not-connected" in refused(stack, owner, "list_kadr_jobs")
    assert "kadr-not-connected" in refused(
        stack, owner, "send_to_kadr", talent_id=talent_id, job_id="job_0001"
    )

    everything = str(
        [listed, members, open_tasks, drafts, stats, pools_report, sources, compliance, usage]
    )
    assert email not in everything
    assert "7778899" not in everything

    blocked = ok(stack, owner, "mark_do_not_contact", talent_id=talent_id)
    assert blocked["status"] == "do_not_contact"
    assert set(blocked["contactability"].values()) == {"blocked"}
    assert owner.get(f"/v1/talent/{talent_id}")["status"] == "do_not_contact"

    viewer = join(stack, owner, name="Mina Sadeghi", role="viewer").login()
    assert ok(stack, viewer, "list_pools")["items"] == []
    assert ok(stack, viewer, "get_sourcing_report", kind="pools")["kind"] == "pools"
    for tool, arguments in (
        ("create_pool", {"name": "Not mine"}),
        ("add_note", {"talent_id": talent_id, "body": "x"}),
        ("create_task", {"title": "x"}),
        ("mark_do_not_contact", {"talent_id": talent_id}),
        ("pause_campaign", {"campaign_id": campaign_id}),
        ("send_to_kadr", {"talent_id": talent_id, "job_id": "job_0001"}),
        ("list_campaigns", {}),
        ("list_missions", {}),
        ("list_replies", {}),
        ("list_saved_searches", {}),
        ("get_compliance_summary", {}),
    ):
        assert "forbidden" in refused(stack, viewer, tool, **arguments), tool
    assert "not-found" in refused(stack, viewer, "list_pool_members", pool_id=pool["pool_id"])
    stranger = sign_up(stack, name="Stranger", org="Other Desk").login()
    stranger.org_id = owner.org_id
    assert call(stack, stranger, "list_pools", {})["isError"]
    assert call(stack, None, "list_pools", {})["isError"]

    audit = {
        a
        for (a,) in stack.sql(
            "select action from audit_log where action like 'mcp.%' and tenant_id = $1",
            owner.org_id,
        )
    }
    assert {
        "mcp.create_pool",
        "mcp.list_pools",
        "mcp.list_pool_members",
        "mcp.add_note",
        "mcp.create_task",
        "mcp.complete_task",
        "mcp.list_campaigns",
        "mcp.get_campaign_stats",
        "mcp.get_sourcing_report",
        "mcp.get_compliance_summary",
        "mcp.get_usage",
        "mcp.mark_do_not_contact",
    } <= audit
