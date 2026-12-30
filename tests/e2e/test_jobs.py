import asyncio
import secrets
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
from actors import Mailbox, Persona, eventually, sign_up
from stack import Stack
from test_campaigns import person, pool_of, team

from ahanroba_common.auth import ServiceTokenProvider
from ahanroba_common.platform import PlatformClient


def service_token(stack: Stack, client_id: str = "ahanroba-agent") -> str:
    provider = ServiceTokenProvider(
        f"{stack.core}/oauth/token", client_id, stack.secrets.clients[client_id]
    )
    return asyncio.run(provider.token())


def run_job(stack: Stack, name: str) -> dict[str, Any]:
    resp = httpx.post(
        f"{stack.api}/internal/v1/jobs/{name}",
        headers={"Authorization": f"Bearer {service_token(stack)}"},
        timeout=300,
    )
    assert resp.status_code == 200, f"{name}: {resp.status_code} {resp.text[:500]}"
    body = resp.json()
    assert body["job"] == name
    result: dict[str, Any] = body["result"]
    assert result is not None, f"{name} was locked by another run"
    assert result.get("failed", 0) == 0, f"{name} failed for some tenants: {result}"
    return result


def notifications(persona: Persona, kind: str) -> list[dict[str, Any]]:
    return [n for n in persona.get("/v1/notifications", limit=100) if n["kind"] == kind]


def core_usage(stack: Stack, org_id: str) -> dict[str, int]:
    async def read() -> dict[str, int]:
        tokens = ServiceTokenProvider(
            f"{stack.core}/oauth/token", "ahanroba-api", stack.secrets.clients["ahanroba-api"]
        )
        client = PlatformClient(f"{stack.core}/platform/v1", tokens)
        try:
            usage: dict[str, int] = (await client.entitlements(org_id))["usage"]
            return usage
        finally:
            await client.aclose()

    return asyncio.run(read())


SHIFTS = {
    "snooze_until": "update talent_records set snooze_until = $2 where id = $1",
    "retention_until": "update talent_records set retention_until = $2 where id = $1",
    "export_created": "update export_jobs set created_at = $2 where id = $1",
    "request_created": "update network_contact_requests set created_at = $2 where id = $1",
    "sender_created": "update senders set created_at = $2 where id = $1",
    "views_of_tenant": "update network_views set viewed_at = $2 where tenant_id = $1",
    "collected_at": "update provenances set collected_at = $2 where talent_id = $1",
    "last_interaction": "update talent_records set last_interaction_at = $2 where id = $1",
}


def shift(stack: Stack, what: str, key: str, at: datetime) -> None:
    stack.sql(SHIFTS[what], key, at)


def test_jobs_endpoint_is_for_services_only(stack: Stack) -> None:
    owner = sign_up(stack, name="Negar", org=f"Talent Agency {secrets.token_hex(2)}").login()
    url = f"{stack.api}/internal/v1/jobs/purge"
    assert httpx.post(url).status_code == 401
    as_user = httpx.post(url, headers={"Authorization": f"Bearer {owner.token}"})
    assert as_user.status_code == 401
    assert as_user.headers["content-type"].startswith("application/problem+json")
    wrong_client = httpx.post(
        url, headers={"Authorization": f"Bearer {service_token(stack, 'ahanroba-api')}"}
    )
    assert wrong_client.status_code == 403
    unknown = httpx.post(
        f"{stack.api}/internal/v1/jobs/does_not_exist",
        headers={"Authorization": f"Bearer {service_token(stack)}"},
    )
    assert unknown.status_code == 404


def test_task_due_and_not_now_reminders(stack: Stack) -> None:
    _, recruiter = team(stack)
    tag = secrets.token_hex(3)
    talent = recruiter.post("/v1/talent", person("Nima Farhadi", f"nima.{tag}@candidate.test"))[
        "id"
    ]
    current = datetime.now(UTC)
    overdue = recruiter.post(
        "/v1/tasks",
        {
            "talent_id": talent,
            "assignee_id": recruiter.user_id,
            "title": f"Follow-up call {tag}",
            "due_at": (current - timedelta(minutes=5)).isoformat(),
        },
    )
    later = recruiter.post(
        "/v1/tasks",
        {
            "assignee_id": recruiter.user_id,
            "title": f"Next week's meeting {tag}",
            "due_at": (current + timedelta(days=3)).isoformat(),
        },
    )
    assert run_job(stack, "task_due_reminders")["reminded"] >= 1
    mine = notifications(recruiter, "task_due")
    assert len(mine) == 1
    assert mine[0]["title"] == "A follow-up is overdue"
    assert mine[0]["link"] == "/tasks"
    persian = notifications(recruiter.speaking("fa"), "task_due")
    assert [n["title"] for n in persian] == ["زمان پیگیری گذشته است"]
    for notice in mine + persian:
        assert notice["link"] == "/tasks"
        assert talent not in str(notice)
        assert f"Follow-up call {tag}" not in str(notice)
    run_job(stack, "task_due_reminders")
    assert [n["id"] for n in notifications(recruiter, "task_due")] == [mine[0]["id"]]

    moved = recruiter.api.patch(
        f"/v1/tasks/{later['id']}",
        json={"due_at": (datetime.now(UTC) + timedelta(minutes=10)).isoformat()},
    )
    assert moved.status_code == 200, moved.text
    run_job(stack, "task_due_reminders")
    titles = {n["title"] for n in notifications(recruiter, "task_due")}
    assert titles == {"A follow-up is overdue", f"Due soon: Next week's meeting {tag}"}
    persian_titles = {n["title"] for n in notifications(recruiter.speaking("fa"), "task_due")}
    assert persian_titles == {"زمان پیگیری گذشته است", f"نزدیک: Next week's meeting {tag}"}
    done = recruiter.api.patch(f"/v1/tasks/{overdue['id']}", json={"status": "done"})
    assert done.status_code == 200

    snoozed = recruiter.post("/v1/talent", person("Bahar Nikou", f"bahar.{tag}@candidate.test"))
    etag = recruiter.api.get(f"/v1/talent/{snoozed['id']}").headers["etag"]
    owned = recruiter.api.patch(
        f"/v1/talent/{snoozed['id']}",
        json={"owner_id": recruiter.user_id},
        headers={"If-Match": etag},
    )
    assert owned.status_code == 200, owned.text
    shift(stack, "snooze_until", snoozed["id"], current - timedelta(minutes=1))
    assert run_job(stack, "not_now_reminders")["reminders"] >= 1
    tasks = recruiter.get("/v1/tasks", assignee=recruiter.user_id, status="open")["items"]
    reminders = [t for t in tasks if t["talent_id"] == snoozed["id"]]
    assert len(reminders) == 1
    assert reminders[0]["kind"] == "reminder"
    assert reminders[0]["title"] == "“Not now” reminder: the time they asked for has come"
    assert reminders[0]["source_ref"].startswith(f"not_now:{snoozed['id']}:")
    assert recruiter.get(f"/v1/talent/{snoozed['id']}")["snooze_until"] is None
    run_job(stack, "not_now_reminders")
    tasks = recruiter.get("/v1/tasks", assignee=recruiter.user_id, status="open")["items"]
    assert len([t for t in tasks if t["talent_id"] == snoozed["id"]]) == 1


def test_retention_archives_then_deletes_and_recheck_stops_the_sequence(stack: Stack) -> None:
    owner, recruiter = team(stack)
    tag = secrets.token_hex(3)
    email = f"farhad.{tag}@candidate.test"
    enrolled = recruiter.post("/v1/talent", person("Farhad Kiani", email))["id"]
    keep = recruiter.post("/v1/talent", person("Roya Sadri", f"roya.{tag}@candidate.test"))["id"]
    cid = recruiter.post(
        "/v1/campaigns",
        {
            "name": f"Backend {tag}",
            "role_title": "Backend developer",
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
    Mailbox(stack).find(email, "Hi Farhad", timeout=90)

    current = datetime.now(UTC)
    shift(stack, "retention_until", keep, current + timedelta(days=20))
    shift(stack, "retention_until", enrolled, current - timedelta(days=1))
    assert run_job(stack, "re_permission_suggest")["candidates"] >= 1
    suggested = notifications(owner, "re_permission_suggested")
    assert suggested
    assert suggested[0]["link"] == "/compliance?tab=retention"
    assert suggested[0]["title"].endswith("people are ready for a re-permission campaign")
    assert suggested[0]["body"] == (
        "Their retention ends within 60 days or their permission to contact is stale."
    )

    assert run_job(stack, "retention")["archived"] >= 1
    assert recruiter.get(f"/v1/talent/{enrolled}")["status"] == "archived"
    assert recruiter.get(f"/v1/talent/{keep}")["status"] == "active"

    assert run_job(stack, "campaign_recheck")["stopped"] >= 1
    enrollment = recruiter.get(f"/v1/campaigns/{cid}/enrollments")["items"][0]
    assert enrollment["state"] == "stopped"
    assert enrollment["stopped_reason"] == "archived"
    eventually(
        lambda: recruiter.get(f"/v1/campaigns/{cid}")["status"] == "completed",
        30,
        1,
        "campaign completes once its last enrollment stops",
    )

    shift(stack, "retention_until", enrolled, current - timedelta(days=31))
    assert run_job(stack, "retention")["deleted"] >= 1
    assert recruiter.api.get(f"/v1/talent/{enrolled}").status_code == 404
    assert recruiter.api.get(f"/v1/talent/{keep}").status_code == 200
    sweeps = stack.sql(
        "select count(*) from audit_log where tenant_id = $1 and action = 'retention.sweep'",
        owner.org_id,
    )
    assert sweeps[0][0] >= 2


def test_mass_exports_raise_an_anomaly_and_purge_expires_old_exports(stack: Stack) -> None:
    owner, recruiter = team(stack)
    tag = secrets.token_hex(3)
    people = [
        recruiter.post("/v1/talent", person(name, f"{key}.{tag}@candidate.test"))["id"]
        for key, name in (("omid", "Omid Kaveh"), ("ziba", "Ziba Ranjbar"))
    ]
    pool = pool_of(recruiter, people)

    def completed(export_id: str) -> dict[str, Any]:
        def probe() -> dict[str, Any] | None:
            export: dict[str, Any] = owner.get(f"/v1/exports/{export_id}")
            return export if export["status"] == "completed" else None

        return eventually(probe, 90, 1, "export ready")

    ready = [
        completed(owner.post("/v1/exports", {"pool_id": pool, "include_contacts": False})["id"])
        for _ in range(3)
    ]
    assert run_job(stack, "anomalies")["flagged"] >= 1
    flagged = notifications(owner, "anomaly_mass_export")
    assert len(flagged) == 1
    assert flagged[0]["link"] == "/settings/team"
    assert flagged[0]["title"] == "Bulk export pattern"
    assert flagged[0]["body"] == f"User {owner.user_id}: 3 in one hour"
    assert ("anomaly.mass_export",) in stack.sql(
        "select action from audit_log where tenant_id = $1 and target = $2",
        owner.org_id,
        owner.user_id,
    )
    run_job(stack, "anomalies")
    assert len(notifications(owner, "anomaly_mass_export")) == 1

    old, fresh = ready[0], ready[1]
    assert httpx.get(old["url"]).status_code == 200
    shift(stack, "export_created", old["id"], datetime.now(UTC) - timedelta(days=8))
    assert run_job(stack, "purge")["exports"] >= 1
    assert owner.api.get(f"/v1/exports/{old['id']}").status_code == 404
    assert httpx.get(old["url"]).status_code == 404
    assert owner.api.get(f"/v1/exports/{fresh['id']}").status_code == 200
    assert httpx.get(fresh["url"]).status_code == 200


def network_profile(stack: Stack, owner: Persona, tag: str) -> str:
    seeker = sign_up(stack, name="Pouya Sharifi", kind="candidate")
    headline = f"Data engineer {tag}"
    saved = seeker.form(
        "/me/profile",
        {
            "headline": headline,
            "city": "Shiraz",
            "experience_years": "۴",
            "skills": "Spark، Airflow، Python",
            "summary": "Four years building data pipelines.",
            "discoverable": "1",
            "visible_fields": ["headline", "city", "experience_years", "skills", "summary"],
        },
    )
    assert saved.status_code == 303

    def found() -> dict[str, Any] | None:
        result = owner.api.post(
            "/v1/search", json={"query": "data engineer spark airflow", "scope": "network"}
        )
        assert result.status_code == 200, result.text
        items = result.json()["network"]["items"]
        return next((i for i in items if i["headline"] == headline), None)

    hit = eventually(found, 60, 2, "network profile discoverable")
    return str(hit["network_ref"]).removeprefix("network:")


def test_usage_is_reported_once_and_stale_contact_requests_expire(stack: Stack) -> None:
    owner = sign_up(stack, name="Mina", org=f"Talent Agency {secrets.token_hex(2)}").login()
    profile_id = network_profile(stack, owner, secrets.token_hex(3))
    viewed = owner.get(f"/v1/network/profiles/{profile_id}")
    assert viewed["charged"] is True
    assert viewed["experience_years"] == 4
    assert viewed["skills"] == ["Spark", "Airflow", "Python"]
    request = owner.post(
        "/v1/network/contact-requests",
        {"profile_id": profile_id, "message": "Hi, could we talk about a data engineering role?"},
    )
    assert request["status"] == "pending"

    previous_hour = datetime.now(UTC).replace(minute=0, second=0, microsecond=0) - timedelta(
        minutes=30
    )
    shift(stack, "views_of_tenant", owner.org_id, previous_hour)
    assert core_usage(stack, owner.org_id).get("network_view", 0) == 0
    assert run_job(stack, "usage_report")["reported"] >= 1
    assert core_usage(stack, owner.org_id)["network_view"] == 1
    run_job(stack, "usage_report")
    assert core_usage(stack, owner.org_id)["network_view"] == 1

    shift(stack, "request_created", request["id"], datetime.now(UTC) - timedelta(days=15))
    assert run_job(stack, "network_request_expiry")["expired"] >= 1
    expired = owner.get(f"/v1/network/contact-requests/{request['id']}")
    assert expired["status"] == "expired"
    assert expired["decided_at"]


def sender_row(persona: Persona, sender_id: str) -> dict[str, Any]:
    listed = persona.get("/v1/senders")
    rows = listed["items"] if isinstance(listed, dict) else listed
    return next(s for s in rows if s["id"] == sender_id)


def test_sender_warmup_health_and_nightly_contactability(stack: Stack) -> None:
    owner, recruiter = team(stack)
    tag = secrets.token_hex(3)
    address = f"hoda.{tag}@agency.test"
    host, port = stack.smtp
    connected = recruiter.form(
        "/account/connections",
        {
            "org_id": owner.org_id,
            "address": address,
            "display_name": "Hoda Rostami",
            "host": host,
            "port": str(port),
            "security": "none",
        },
        source="/account",
    )
    assert connected.status_code == 303, connected.text[:400]
    mailbox = next(m for m in recruiter.get("/v1/senders/connections") if m["address"] == address)
    sender = recruiter.post(
        "/v1/senders", {"type": "mailbox", "connection_id": mailbox["connection_id"]}
    )
    assert sender["warmup_stage"] == 0
    shift(stack, "sender_created", sender["id"], datetime.now(UTC) - timedelta(days=8))
    assert run_job(stack, "sender_warmup")["advanced"] >= 1
    assert sender_row(recruiter, sender["id"])["warmup_stage"] == 1
    run_job(stack, "sender_warmup")
    assert sender_row(recruiter, sender["id"])["warmup_stage"] == 1
    assert run_job(stack, "sender_health")["senders"] >= 1
    assert sender_row(recruiter, sender["id"])["health"] == "ok"

    talent = recruiter.post("/v1/talent", person("Sina Pakzad", f"sina.{tag}@candidate.test"))["id"]
    before = recruiter.get(f"/v1/talent/{talent}")["contactability_detail"]
    assert {c["channel"]: c["state"] for c in before}["email"] == "allowed"
    long_ago = datetime.now(UTC) - timedelta(days=900)
    shift(stack, "collected_at", talent, long_ago)
    shift(stack, "last_interaction", talent, long_ago)
    recomputed = run_job(stack, "recompute_contactability")
    assert recomputed["records"] >= 1
    assert recomputed["re_permission_only"] >= 1
    after = recruiter.get(f"/v1/talent/{talent}")["contactability_detail"]
    email = next(c for c in after if c["channel"] == "email")
    assert email["state"] == "re_permission_only"
    assert email["reason"] == "stale_relationship"
