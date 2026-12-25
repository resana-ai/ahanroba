import re
import secrets
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import pytest
from actors import Mailbox, Persona, eventually, idem, join, reply_by_email, report_spam, sign_up
from stack import Stack

from ahanroba_common.jalali import format_jalali

PROFILES = {
    "en": {"headline": "Backend developer", "city": "Tehran"},
    "fa": {"headline": "توسعه‌دهنده‌ی بک‌اند", "city": "تهران"},
}


def person(
    name: str,
    email: str,
    *,
    basis: str = "candidate_submitted",
    days_ago: int = 40,
    locale: str = "en",
) -> dict[str, Any]:
    return {
        f"name_{locale}": name,
        **PROFILES[locale],
        "experience_years": 5,
        "skills": ["python", "django"],
        "contacts": [{"type": "email", "value": email}],
        "provenance": {
            "source_type": "cv_upload",
            "lawful_basis": basis,
            "collected_at": (datetime.now(UTC) - timedelta(days=days_ago)).isoformat(),
            "evidence_ref": "careers-inbox",
        },
    }


def update_settings(owner: Persona, changes: dict[str, Any]) -> dict[str, Any]:
    current = owner.api.get("/v1/settings")
    resp = owner.api.patch(
        "/v1/settings", json=changes, headers={"If-Match": current.headers["etag"]}
    )
    assert resp.status_code == 200, resp.text
    settings: dict[str, Any] = resp.json()
    return settings


def open_window(owner: Persona) -> None:
    update_settings(
        owner,
        {
            "send_hours_start": "00:00",
            "send_hours_end": "23:59",
            "skip_fridays": False,
            "skip_holidays": False,
        },
    )


def team(stack: Stack) -> tuple[Persona, Persona]:
    owner = sign_up(stack, name="Negar Karimi", org=f"Talent Agency {secrets.token_hex(2)}").login()
    open_window(owner)
    recruiter = join(stack, owner, name="Sara Ahmadi", role="recruiter")
    eventually(lambda: recruiter.api.get("/v1/me").json().get("role") == "recruiter", 30)
    return owner, recruiter


def pool_of(recruiter: Persona, ids: list[str], name: str = "Backend Tehran") -> str:
    pool = recruiter.post("/v1/pools", {"name": name})
    added = recruiter.post(f"/v1/pools/{pool['id']}/members", {"talent_refs": ids})
    assert sorted(added["added"]) == sorted(ids)
    return str(pool["id"])


def notifications_of(persona: Persona, kind: str) -> list[dict[str, Any]]:
    return [n for n in persona.get("/v1/notifications", limit=100) if n["kind"] == kind]


def inbox_reply(recruiter: Persona, talent_id: str) -> dict[str, Any] | None:
    items = recruiter.get("/v1/inbox")["items"]
    return next((r for r in items if r["talent_id"] == talent_id), None)


def email_reason(recruiter: Persona, talent_id: str) -> str | None:
    states = {
        s["channel"]: s["reason"] for s in recruiter.get(f"/v1/talent/{talent_id}/contactability")
    }
    return states.get("email")


def timeline_summaries(recruiter: Persona, talent_id: str, kind: str) -> list[str]:
    return [
        e["summary"]
        for e in recruiter.get(f"/v1/talent/{talent_id}/timeline")["items"]
        if e["kind"] == kind
    ]


@pytest.mark.ai
def test_campaign_lifecycle_with_consent_replies_and_unsubscribe(stack: Stack) -> None:
    owner, recruiter = team(stack)
    assert owner.get("/v1/settings")["locale"] == "en"
    tag = secrets.token_hex(3)
    emails = {k: f"{k}.{tag}@candidate.test" for k in ("ali", "maryam", "old", "unknown")}
    ali = recruiter.post("/v1/talent", person("Ali Kazemi", emails["ali"]))["id"]
    maryam = recruiter.post("/v1/talent", person("Maryam Nouri", emails["maryam"]))["id"]
    stale = recruiter.post("/v1/talent", person("Hossein Ghadimi", emails["old"], days_ago=900))[
        "id"
    ]
    unknown = recruiter.post(
        "/v1/talent", person("Navid Bahrami", emails["unknown"], basis="unknown")
    )["id"]
    pool_id = pool_of(recruiter, [ali, maryam, stale, unknown])
    campaign = recruiter.post(
        "/v1/campaigns",
        {
            "name": "Backend hiring",
            "role_title": "Backend developer",
            "audience": {"kind": "pool", "pool_id": pool_id},
        },
    )
    assert campaign["status"] == "draft"
    assert campaign["locale"] == "en"
    assert len(campaign["steps"]) == 1
    preview = recruiter.post(f"/v1/campaigns/{campaign['id']}/preview")
    assert preview["audience"]["included"] == 2
    assert preview["audience"]["excluded_by_reason"] == {
        "unknown_basis": 1,
        "re_permission_only": 1,
    }
    assert preview["lint"]["passed"] is True
    assert {s["talent_id"] for s in preview["samples"]} == {ali, maryam}
    assert all("{{" not in s["body"] for s in preview["samples"])
    samples = {s["talent_id"]: s for s in preview["samples"]}
    assert samples[ali]["body"].startswith("Hi Ali,")
    assert "You sent your CV to" in samples[ali]["body"]
    assert "To stop receiving messages:" in samples[ali]["body"]
    assert samples[ali]["subject"].startswith("Backend developer at ")
    launched = recruiter.post(
        f"/v1/campaigns/{campaign['id']}/launch", {"note_for_approver": "First outreach"}
    )
    assert launched["status"] == "pending_approval"
    assert launched["approval_id"]
    again = recruiter.api.post(f"/v1/campaigns/{campaign['id']}/launch", json={}, headers=idem())
    assert again.status_code == 409
    assert again.json()["type"].endswith("/approval-pending")
    assert again.json()["title"] == "Approval is still pending"
    pending = owner.get("/v1/approvals", status="pending")
    card = next(a for a in pending if a["approval_id"] == launched["approval_id"])
    assert card["can_decide"] is True
    viewer = join(stack, owner, name="Mina Sadeghi", role="viewer")
    denied = viewer.api.post(
        f"/v1/approvals/{launched['approval_id']}/decision",
        json={"decision": "approved"},
        headers=idem(),
    )
    assert denied.status_code == 403
    recruiter.post(f"/v1/approvals/{launched['approval_id']}/decision", {"decision": "approved"})
    eventually(
        lambda: recruiter.get(f"/v1/campaigns/{campaign['id']}")["status"] == "running",
        60,
        1,
        "campaign running after approval",
    )
    mail = Mailbox(stack)
    ali_mail = mail.find(emails["ali"], "Hi Ali", timeout=90)
    assert re.search(r"/p/[A-Za-z0-9_\-]+", ali_mail["Text"]), ali_mail["Text"]
    assert "You sent your CV to" in ali_mail["Text"]
    headers = mail.headers(ali_mail)
    assert headers["List-Unsubscribe-Post"] == ["List-Unsubscribe=One-Click"]
    assert "/api/v1/public/preferences/" in headers["List-Unsubscribe"][0]
    assert ali_mail["ReplyTo"][0]["Address"].endswith("@reply.resana.test")
    maryam_mail = mail.find(emails["maryam"], "Hi Maryam", timeout=60)
    assert not mail.all(emails["old"])
    assert not mail.all(emails["unknown"])
    eventually(
        lambda: (
            recruiter.get(f"/v1/campaigns/{campaign['id']}/stats")["totals"].get("sent", 0) >= 2
        ),
        60,
        1,
        "delivery stats",
    )
    reply_by_email(stack, ali_mail, "Hi, I'm very interested. When can we talk?")
    reply = eventually(lambda: inbox_reply(recruiter, ali), 90, 1, "reply classified in the inbox")
    assert reply["reply_class"] == "interested"
    assert "very interested" in (reply["body"] or "")
    assert "recruiter wrote" not in (reply["body"] or "")
    task = eventually(
        lambda: next(
            (
                t
                for t in recruiter.get("/v1/tasks", status="open")["items"]
                if t["talent_id"] == ali and t["kind"] == "follow_up"
            ),
            None,
        ),
        30,
        what="follow-up task",
    )
    assert task["title"] == "Follow up on an “interested” reply"
    notice = eventually(
        lambda: next(iter(notifications_of(recruiter, "reply_interested")), None),
        30,
        1,
        "campaign owner told about the interested reply",
    )
    assert notice["title"] == "Interested reply from Ali Kazemi"
    assert notice["body"] == "Backend hiring"
    assert notice["link"] == "/inbox"
    reply_by_email(stack, maryam_mail, "Please stop emailing me and remove me from your list.")
    eventually(
        lambda: email_reason(recruiter, maryam) == "unsubscribed", 90, 1, "unsubscribe honoured"
    )
    enrollments = {
        e["talent_id"]: e["state"]
        for e in recruiter.get(f"/v1/campaigns/{campaign['id']}/enrollments")["items"]
    }
    assert enrollments[maryam] == "unsubscribed"
    assert enrollments[ali] in {"replied", "stopped"}
    kinds = [e["kind"] for e in recruiter.get(f"/v1/talent/{ali}/timeline")["items"]]
    assert "message_sent" in kinds
    assert "reply" in kinds
    assert "Interested" in timeline_summaries(recruiter, ali, "reply")
    assert "Unsubscribe" in timeline_summaries(recruiter, maryam, "reply")
    eventually(
        lambda: (
            "Unsubscribed from all channels"
            in timeline_summaries(recruiter, maryam, "unsubscribed")
        ),
        30,
        1,
        "unsubscribe on the timeline",
    )


@pytest.mark.ai
def test_persian_org_campaign_speaks_persian_and_understands_persian_replies(
    stack: Stack,
) -> None:
    owner, recruiter = team(stack)
    assert update_settings(owner, {"locale": "fa"})["locale"] == "fa"
    tag = secrets.token_hex(3)
    emails = {k: f"{k}.{tag}@candidate.test" for k in ("ali", "maryam", "kaveh")}
    ali = recruiter.post("/v1/talent", person("علی کاظمی", emails["ali"], locale="fa"))["id"]
    maryam = recruiter.post("/v1/talent", person("مریم نوری", emails["maryam"], locale="fa"))["id"]
    kaveh = recruiter.post("/v1/talent", person("کاوه صالحی", emails["kaveh"], locale="fa"))["id"]
    campaign = recruiter.post(
        "/v1/campaigns",
        {
            "name": "جذب بک‌اند",
            "role_title": "توسعه‌دهنده‌ی بک‌اند",
            "audience": {
                "kind": "pool",
                "pool_id": pool_of(recruiter, [ali, maryam, kaveh], "بک‌اند تهران"),
            },
        },
    )
    assert campaign["locale"] == "fa"
    preview = recruiter.post(f"/v1/campaigns/{campaign['id']}/preview")
    assert preview["lint"]["passed"] is True
    assert all(s["body"].startswith("سلام ") for s in preview["samples"])
    launched = recruiter.post(f"/v1/campaigns/{campaign['id']}/launch", {})
    again = recruiter.speaking("fa").api.post(
        f"/v1/campaigns/{campaign['id']}/launch", json={}, headers=idem()
    )
    assert again.status_code == 409
    assert again.json()["title"] == "کمپین هنوز تأیید نشده است"
    owner.post(f"/v1/approvals/{launched['approval_id']}/decision", {"decision": "approved"})
    mail = Mailbox(stack)
    ali_mail = mail.find(emails["ali"], "سلام علی", timeout=90)
    assert ali_mail["Subject"].startswith("فرصت توسعه‌دهنده‌ی بک‌اند در ")
    assert re.search(r"رزومه‌تان را در [۰-۹]{4} برای .+ فرستاده بودید", ali_mail["Text"])
    assert "اگر نمی‌خواهید پیامی بگیرید" in ali_mail["Text"]
    assert "Hi " not in ali_mail["Text"]
    maryam_mail = mail.find(emails["maryam"], "سلام مریم", timeout=60)
    kaveh_mail = mail.find(emails["kaveh"], "سلام کاوه", timeout=60)

    reply_by_email(stack, ali_mail, "سلام، خیلی علاقه‌مندم. کی می‌توانیم صحبت کنیم؟")
    reply_by_email(stack, maryam_mail, "لطفاً دیگر به من پیام ندهید. لغو")
    back = format_jalali((datetime.now(UTC) + timedelta(days=20)).date())
    reply_by_email(stack, kaveh_mail, f"پاسخ خودکار: تا {back} در مرخصی هستم.", auto=True)

    reply = eventually(lambda: inbox_reply(recruiter, ali), 90, 1, "Persian reply classified")
    assert reply["reply_class"] == "interested"
    assert "علاقه‌مندم" in (reply["body"] or "")
    task = eventually(
        lambda: next(
            (
                t
                for t in recruiter.get("/v1/tasks", status="open")["items"]
                if t["talent_id"] == ali and t["kind"] == "follow_up"
            ),
            None,
        ),
        30,
        what="follow-up task in the organisation's language",
    )
    assert task["title"] == "پیگیری پاسخ «علاقه‌مندم»"
    assert "علاقه‌مند" in timeline_summaries(recruiter, ali, "reply")
    english = eventually(
        lambda: next(iter(notifications_of(recruiter, "reply_interested")), None),
        30,
        1,
        "interested reply notification",
    )
    assert english["title"] == "Interested reply from علی کاظمی"
    persian = next(iter(notifications_of(recruiter.speaking("fa"), "reply_interested")))
    assert persian["id"] == english["id"]
    assert persian["title"] == "پاسخ «علاقه‌مندم» از علی کاظمی"
    assert persian["body"] == "جذب بک‌اند"

    eventually(
        lambda: email_reason(recruiter, maryam) == "unsubscribed",
        90,
        1,
        "Persian unsubscribe words honoured",
    )
    unsubscribed = eventually(
        lambda: inbox_reply(recruiter, maryam), 60, 1, "Persian unsubscribe in the inbox"
    )
    assert unsubscribed["reply_class"] == "unsubscribe"
    eventually(
        lambda: "لغو همه‌ی کانال‌ها" in timeline_summaries(recruiter, maryam, "unsubscribed"),
        30,
        1,
        "Persian unsubscribe on the timeline",
    )

    auto = eventually(lambda: inbox_reply(recruiter, kaveh), 90, 1, "Persian out-of-office")
    assert auto["reply_class"] == "auto_reply"
    assert "مرخصی" in (auto["body"] or "")
    enrollments = {
        e["talent_id"]: e
        for e in recruiter.get(f"/v1/campaigns/{campaign['id']}/enrollments")["items"]
    }
    assert enrollments[maryam]["state"] == "unsubscribed"
    assert enrollments[kaveh]["state"] not in {"replied", "unsubscribed"}
    assert enrollments[kaveh]["stopped_reason"] is None
    open_tasks = recruiter.get("/v1/tasks", status="open")["items"]
    assert not any(t["talent_id"] == kaveh and t["kind"] == "follow_up" for t in open_tasks)


def test_one_tap_unsubscribe_link_and_preference_page(stack: Stack) -> None:
    owner, recruiter = team(stack)
    email = f"nima.{secrets.token_hex(3)}@candidate.test"
    talent = recruiter.post("/v1/talent", person("Nima Farhadi", email))["id"]
    campaign = recruiter.post(
        "/v1/campaigns",
        {"name": "One tap", "audience": {"kind": "pool", "pool_id": pool_of(recruiter, [talent])}},
    )
    launched = recruiter.post(f"/v1/campaigns/{campaign['id']}/launch", {})
    owner.post(f"/v1/approvals/{launched['approval_id']}/decision", {"decision": "approved"})
    message = Mailbox(stack).find(email, "Hi Nima", timeout=90)
    token = re.search(r"/p/([A-Za-z0-9_\-]+)", message["Text"])
    assert token is not None
    page = httpx.get(f"{stack.api}/v1/public/preferences/{token.group(1)}")
    assert page.status_code == 200, page.text
    body = page.json()
    assert body["org_name"]
    assert body["provenance"].startswith("You sent your CV to")
    assert any(c["channel"] == "email" and c["state"] == "subscribed" for c in body["channels"])
    unsub = httpx.post(f"{stack.api}/v1/public/preferences/{token.group(1)}/unsubscribe")
    assert unsub.status_code == 200
    assert unsub.json()["message"] == "You will not receive any more messages from this sender."
    after = httpx.get(f"{stack.api}/v1/public/preferences/{token.group(1)}").json()
    assert all(c["state"] != "subscribed" for c in after["channels"] if c["channel"] == "email")
    assert email_reason(recruiter, talent) == "unsubscribed"


def test_campaign_rules_are_enforced(stack: Stack) -> None:
    _, recruiter = team(stack)
    talent = recruiter.post(
        "/v1/talent", person("Nima Farhadi", f"nima.{secrets.token_hex(3)}@candidate.test")
    )["id"]
    cid = recruiter.post(
        "/v1/campaigns",
        {"name": "Rules", "audience": {"kind": "pool", "pool_id": pool_of(recruiter, [talent])}},
    )["id"]
    body = "Hi {{first_name}} {{provenance}} {{unsubscribe_url}}"
    too_many = [
        {"channel": "email", "delay_days": 3, "subject": "s", "body": body} for _ in range(4)
    ]
    assert (
        recruiter.api.put(f"/v1/campaigns/{cid}/steps", json={"steps": too_many}).status_code == 422
    )
    short_gap = [
        {"channel": "email", "delay_days": 0, "subject": "s", "body": body},
        {"channel": "email", "delay_days": 1, "subject": "s", "body": body},
    ]
    gap = recruiter.api.put(f"/v1/campaigns/{cid}/steps", json={"steps": short_gap})
    assert gap.status_code == 409
    assert gap.json()["type"].endswith("/steps-too-close")
    assert gap.json()["title"] == "Steps are closer together than the minimum set in settings"
    no_unsub = [
        {
            "channel": "email",
            "delay_days": 0,
            "subject": "s",
            "body": "Hi {{first_name}} {{provenance}}",
        }
    ]
    assert (
        recruiter.api.put(f"/v1/campaigns/{cid}/steps", json={"steps": no_unsub}).status_code == 200
    )
    preview = recruiter.post(f"/v1/campaigns/{cid}/preview")
    assert preview["lint"]["passed"] is False
    launch = recruiter.api.post(f"/v1/campaigns/{cid}/launch", json={}, headers=idem())
    assert launch.status_code == 422
    pressure = [
        {
            "channel": "email",
            "delay_days": 0,
            "subject": "Opportunity",
            "body": "Hi {{first_name}}, this offer is open only today and your hire is guaranteed! {{provenance}} {{unsubscribe_url}}",
        }
    ]
    assert (
        recruiter.api.put(f"/v1/campaigns/{cid}/steps", json={"steps": pressure}).status_code == 200
    )
    linted = recruiter.post(f"/v1/campaigns/{cid}/preview")["lint"]
    assert linted["passed"] is False
    kinds = {v["kind"] for v in linted["violations"]}
    assert {"pressure", "false_promise"} <= kinds, linted
    persian_pressure = [
        {
            "channel": "email",
            "delay_days": 0,
            "subject": "فرصت",
            "body": "سلام {{first_name}}، فقط امروز فرصت دارید و استخدام شما قطعی است! {{provenance}} {{unsubscribe_url}}",
        }
    ]
    assert (
        recruiter.api.put(
            f"/v1/campaigns/{cid}/steps", json={"steps": persian_pressure}
        ).status_code
        == 200
    )
    persian = recruiter.post(f"/v1/campaigns/{cid}/preview")["lint"]
    assert persian["passed"] is False
    assert {v["term"] for v in persian["violations"] if v["kind"] == "pressure"} >= {"فقط امروز"}


def test_spam_complaint_feedback_loop_suppresses_and_counts(stack: Stack) -> None:
    owner, recruiter = team(stack)
    email = f"kian.{secrets.token_hex(3)}@candidate.test"
    talent = recruiter.post("/v1/talent", person("Kian Moradi", email))["id"]
    campaign = recruiter.post(
        "/v1/campaigns",
        {
            "name": "Complaint",
            "audience": {"kind": "pool", "pool_id": pool_of(recruiter, [talent])},
        },
    )
    launched = recruiter.post(f"/v1/campaigns/{campaign['id']}/launch", {})
    owner.post(f"/v1/approvals/{launched['approval_id']}/decision", {"decision": "approved"})
    mail = Mailbox(stack)
    message = mail.find(email, "Hi Kian", timeout=90)
    report_spam(stack, message, mail.headers(message))
    eventually(
        lambda: email_reason(recruiter, talent) == "unsubscribed",
        60,
        1,
        "complaint suppressed the contact",
    )
    eventually(
        lambda: (
            recruiter.get(f"/v1/campaigns/{campaign['id']}/stats")["totals"].get("complained", 0)
            == 1
        ),
        60,
        1,
        "complaint counted in campaign stats",
    )
    summary = owner.get("/v1/compliance/summary")
    assert summary["complaints_30d"] >= 1


def test_recruiter_sends_from_own_connected_mailbox(stack: Stack) -> None:
    owner, recruiter = team(stack)
    address = f"sara.{secrets.token_hex(3)}@agency.test"
    host, port = stack.smtp
    connected = recruiter.form(
        "/account/connections",
        {
            "org_id": owner.org_id,
            "address": address,
            "display_name": "Sara Ahmadi",
            "host": host,
            "port": str(port),
            "security": "none",
        },
        source="/account",
    )
    assert connected.status_code == 303, connected.text[:400]
    assert "notice=org.connected" in connected.headers["location"]
    mailboxes = recruiter.get("/v1/senders/connections")
    mine = next(m for m in mailboxes if m["address"] == address)
    assert mine["status"] == "connected"
    assert mine["in_use"] is False
    sender = recruiter.post(
        "/v1/senders", {"type": "mailbox", "connection_id": mine["connection_id"]}
    )
    assert sender["type"] == "mailbox"
    assert sender["address"] == address
    assert recruiter.get("/v1/senders/connections")[0]["in_use"] is True
    email = f"parisa.{secrets.token_hex(3)}@candidate.test"
    talent = recruiter.post("/v1/talent", person("Parisa Jafari", email))["id"]
    campaign = recruiter.post(
        "/v1/campaigns",
        {
            "name": "From my own mailbox",
            "sender_id": sender["id"],
            "audience": {"kind": "pool", "pool_id": pool_of(recruiter, [talent])},
        },
    )
    launched = recruiter.post(f"/v1/campaigns/{campaign['id']}/launch", {})
    recruiter.post(f"/v1/approvals/{launched['approval_id']}/decision", {"decision": "approved"})
    message = Mailbox(stack).find(email, "Hi Parisa", timeout=90)
    assert message["From"]["Address"] == address


def test_out_of_office_reply_keeps_the_sequence_waiting(stack: Stack) -> None:
    owner, recruiter = team(stack)
    email = f"kaveh.{secrets.token_hex(3)}@candidate.test"
    kaveh = recruiter.post("/v1/talent", person("Kaveh Salehi", email))["id"]
    cid = recruiter.post(
        "/v1/campaigns",
        {
            "name": "Backend follow-up",
            "role_title": "Backend developer",
            "audience": {"kind": "pool", "pool_id": pool_of(recruiter, [kaveh])},
        },
    )["id"]
    body = "Hi {{first_name}},\n{{personal_line}}\n{{provenance}}\n{{unsubscribe_url}}"
    steps = [
        {"channel": "email", "delay_days": 0, "subject": "Working together", "body": body},
        {"channel": "email", "delay_days": 5, "subject": "Following up", "body": body},
    ]
    assert recruiter.api.put(f"/v1/campaigns/{cid}/steps", json={"steps": steps}).status_code == 200
    launched = recruiter.post(f"/v1/campaigns/{cid}/launch", {"note_for_approver": "Follow-up"})
    pending = eventually(
        lambda: next(iter(notifications_of(owner, "campaign_pending_approval")), None),
        30,
        1,
        "approver notified in the app",
    )
    assert pending["title"] == "Campaign “Backend follow-up” is waiting for your approval"
    assert pending["body"] == "1 recipients · 0 excluded"
    assert pending["link"] == "/approvals"
    notice = Mailbox(stack).find(owner.email, "Backend follow-up", timeout=60)
    assert "waiting for your approval" in notice["Subject"]
    assert "/approvals" in notice["Text"]
    owner.post(f"/v1/approvals/{launched['approval_id']}/decision", {"decision": "approved"})
    eventually(
        lambda: recruiter.get(f"/v1/campaigns/{cid}")["status"] == "running",
        60,
        1,
        "campaign running after approval",
    )
    approved = eventually(
        lambda: next(iter(notifications_of(recruiter, "campaign_approved")), None),
        30,
        1,
        "requester told the campaign is running",
    )
    assert approved["title"] == "Campaign “Backend follow-up” was approved and is running"
    first = Mailbox(stack).find(email, "Hi Kaveh", timeout=90)
    back = (datetime.now(UTC) + timedelta(days=20)).date().isoformat()
    reply_by_email(
        stack, first, f"Automatic reply: I am out of the office until {back}.", auto=True
    )
    reply = eventually(lambda: inbox_reply(recruiter, kaveh), 90, 1, "auto reply in the inbox")
    assert reply["reply_class"] == "auto_reply"
    enrollment = next(
        e
        for e in recruiter.get(f"/v1/campaigns/{cid}/enrollments")["items"]
        if e["talent_id"] == kaveh
    )
    assert enrollment["state"] not in {"replied", "stopped", "unsubscribed"}
    assert enrollment["stopped_reason"] is None
    open_tasks = recruiter.get("/v1/tasks", status="open")["items"]
    assert not any(t["talent_id"] == kaveh and t["kind"] == "follow_up" for t in open_tasks)


def test_large_campaign_personalises_everyone_after_approval(stack: Stack) -> None:
    owner, recruiter = team(stack)
    tag = secrets.token_hex(3)
    names = [
        "Ava Brooks",
        "Liam Carter",
        "Mia Douglas",
        "Noah Ellis",
        "Zoe Foster",
        "Ethan Gray",
        "Chloe Hayes",
        "Lucas Irwin",
        "Ella Jensen",
        "Owen Keller",
        "Ruby Lawson",
        "Jack Morgan",
    ]
    emails = {n: f"{n.split()[0].lower()}.{tag}@candidate.test" for n in names}
    ids = {recruiter.post("/v1/talent", person(n, emails[n]))["id"]: n for n in names}
    cid = recruiter.post(
        "/v1/campaigns",
        {
            "name": f"Python backend {tag}",
            "role_title": "Python backend developer",
            "audience": {"kind": "pool", "pool_id": pool_of(recruiter, list(ids))},
        },
    )["id"]
    body = "Hi {{first_name}},\n{{personal_line}}\n{{provenance}}\n{{unsubscribe_url}}"
    steps = [{"channel": "email", "delay_days": 0, "subject": "A Python role", "body": body}]
    assert recruiter.api.put(f"/v1/campaigns/{cid}/steps", json={"steps": steps}).status_code == 200
    launched = recruiter.post(f"/v1/campaigns/{cid}/launch", {})
    assert launched["status"] == "pending_approval"
    queued = recruiter.get(f"/v1/campaigns/{cid}/enrollments", limit=50)["items"]
    assert len(queued) == len(names)
    assert sum(1 for e in queued if e["personal_line"]) == 10
    owner.post(f"/v1/approvals/{launched['approval_id']}/decision", {"decision": "approved"})

    def personalised() -> list[dict[str, Any]] | None:
        items: list[dict[str, Any]] = recruiter.get(f"/v1/campaigns/{cid}/enrollments", limit=50)[
            "items"
        ]
        return items if all(e["personal_line"] for e in items) else None

    everyone = eventually(personalised, 180, 2, "every recipient personalised after approval")
    last = next(e for e in everyone if ids[e["talent_id"]] == names[-1])
    mail = Mailbox(stack).find(emails[names[-1]], "Hi Jack", timeout=120)
    assert last["personal_line"].split()[0] in mail["Text"]
