import csv
import io
import re
import secrets
from datetime import UTC, datetime, timedelta

import httpx
from actors import Mailbox, eventually, reply_by_email
from stack import Stack
from test_campaigns import inbox_reply, person, pool_of, team, timeline_summaries

from ahanroba_common.normalize import to_latin_digits


def preference_token(text: str) -> str:
    match = re.search(r"/p/([A-Za-z0-9_\-]+)", text)
    assert match is not None, text
    return match.group(1)


def test_direct_message_reply_reaches_the_inbox_and_the_owner(stack: Stack) -> None:
    owner, recruiter = team(stack)
    email = f"leila.{secrets.token_hex(3)}@candidate.test"
    talent = recruiter.post("/v1/talent", person("Leila Ghasemi", email))["id"]
    recruiter.api.patch(
        f"/v1/talent/{talent}",
        json={"owner_id": recruiter.user_id},
        headers={"If-Match": recruiter.api.get(f"/v1/talent/{talent}").headers["etag"]},
    )
    sent = recruiter.post(
        f"/v1/talent/{talent}/messages",
        {
            "channel": "email",
            "subject": "A quick chat",
            "body": "Hi Leila, do you have time for a short chat?",
        },
    )
    assert sent["channel"] == "email"
    mail = Mailbox(stack).find(email, "A quick chat", timeout=90)
    assert "/p/" in mail["Text"]
    assert "You sent your CV to" in mail["Text"]
    assert "Manage preferences or request deletion:" in mail["Text"]
    assert "To stop receiving messages:" in mail["Text"]
    assert "A quick chat" in timeline_summaries(recruiter, talent, "message_sent")
    reply_by_email(stack, mail, "Hi, yes, I'm very interested. When can we talk?")
    reply = eventually(lambda: inbox_reply(recruiter, talent), 90, 1, "direct reply in the inbox")
    assert reply["campaign_id"] is None
    assert reply["assignee_id"] == recruiter.user_id
    thread = recruiter.get(f"/v1/inbox/{reply['id']}")
    assert "very interested" in (thread["body"] or "")
    assert thread["outbound"]
    snooze = (datetime.now(UTC) + timedelta(days=90)).date().isoformat()
    changed = recruiter.post(
        f"/v1/inbox/{reply['id']}/classify", {"reply_class": "not_now", "snooze_until": snooze}
    )
    assert changed["reply_class"] == "not_now"
    assert changed["human_override"]
    assigned = recruiter.post(f"/v1/inbox/{reply['id']}/assign", {"assignee_id": owner.user_id})
    assert assigned["assignee_id"] == owner.user_id
    kinds = [e["kind"] for e in recruiter.get(f"/v1/talent/{talent}/timeline")["items"]]
    assert "reply" in kinds


def test_persian_direct_message_preference_page_otp_and_unsubscribe(stack: Stack) -> None:
    _, recruiter = team(stack)
    email = f"leila.{secrets.token_hex(3)}@candidate.test"
    talent = recruiter.post("/v1/talent", person("لیلا قاسمی", email, locale="fa"))["id"]
    recruiter.post(
        f"/v1/talent/{talent}/messages",
        {
            "channel": "email",
            "subject": "گفت‌وگوی کوتاه",
            "body": "سلام لیلا، وقت گفت‌وگو دارید؟",
            "locale": "fa",
        },
    )
    mailbox = Mailbox(stack)
    mail = mailbox.find(email, "گفت‌وگوی کوتاه", timeout=90)
    assert re.search(r"رزومه‌تان را در [۰-۹]{4} برای .+ فرستاده بودید", mail["Text"])
    assert "تنظیم ترجیحات یا درخواست حذف:" in mail["Text"]
    assert "لغو دریافت پیام:" in mail["Text"]
    assert "To stop receiving messages" not in mail["Text"]

    base = f"{stack.api}/v1/public/preferences/{preference_token(mail['Text'])}"
    persian = httpx.get(base, headers={"Accept-Language": "fa"})
    assert persian.status_code == 200, persian.text
    assert persian.json()["locale"] == "fa"
    assert persian.json()["provenance"].startswith("رزومه‌تان را")
    english = httpx.get(base).json()
    assert english["locale"] == "en"
    assert english["provenance"].startswith("You sent your CV to")

    otp = httpx.post(f"{base}/otp", json={"kind": "export"}, headers={"Accept-Language": "fa"})
    assert otp.status_code == 200, otp.text
    code_mail = mailbox.find(email, "کد تأیید رسانا", timeout=60)
    found = re.search(r"کد تأیید رسانا: ([0-9۰-۹]{6})", code_mail["Subject"])
    assert found is not None, code_mail["Subject"]
    assert "Resana" not in code_mail["Subject"]
    request = httpx.post(
        f"{base}/data-request",
        json={
            "otp_id": otp.json()["otp_id"],
            "code": to_latin_digits(found.group(1)),
            "kind": "export",
        },
        headers={"Accept-Language": "fa"},
    )
    assert request.status_code == 200, request.text

    reply_by_email(stack, mail, "لطفاً لغو کنید.")
    reply = eventually(lambda: inbox_reply(recruiter, talent), 90, 1, "Persian reply classified")
    assert reply["reply_class"] == "unsubscribe"
    states = {
        s["channel"]: s["reason"] for s in recruiter.get(f"/v1/talent/{talent}/contactability")
    }
    assert states["email"] == "unsubscribed"


def test_preference_page_actions_otp_data_request_and_fresh_link(stack: Stack) -> None:
    owner, recruiter = team(stack)
    email = f"kian.{secrets.token_hex(3)}@candidate.test"
    talent = recruiter.post("/v1/talent", person("Kian Moradi", email))["id"]
    recruiter.post(
        f"/v1/talent/{talent}/messages",
        {
            "channel": "email",
            "subject": "A new opportunity",
            "body": "Hi Kian, we have a new opening you might like.",
        },
    )
    mailbox = Mailbox(stack)
    token = preference_token(mailbox.find(email, "A new opportunity", timeout=90)["Text"])
    base = f"{stack.api}/v1/public/preferences/{token}"
    page = httpx.get(base)
    assert page.status_code == 200, page.text
    assert page.json()["provenance"].startswith("You sent your CV to")

    snoozed = httpx.post(base, json={"action": "snooze", "months": 6})
    assert snoozed.status_code == 200, snoozed.text
    assert snoozed.json()["snoozed_until"]
    info = httpx.post(
        base, json={"action": "update_info", "headline": "Product manager", "city": "Isfahan"}
    )
    assert info.status_code == 200, info.text
    record = recruiter.get(f"/v1/talent/{talent}")
    assert record["headline"] == "Product manager"
    assert "Updated by the person" in timeline_summaries(recruiter, talent, "updated")
    off = httpx.post(base, json={"action": "unsubscribe", "channel": "email"})
    assert off.status_code == 200
    assert any(
        c["channel"] == "email" and c["state"] == "unsubscribed" for c in off.json()["channels"]
    )
    on = httpx.post(base, json={"action": "resubscribe", "channel": "email"})
    assert on.status_code == 200
    assert any(
        c["channel"] == "email" and c["state"] != "unsubscribed" for c in on.json()["channels"]
    )
    wrong = httpx.post(base, json={"action": "snooze", "months": 5})
    assert wrong.status_code == 422

    otp = httpx.post(f"{base}/otp", json={"kind": "export"})
    assert otp.status_code == 200, otp.text
    assert "@" in otp.json()["sent_to"]
    assert email not in otp.json()["sent_to"]
    code_mail = mailbox.find(email, "Your Resana code", timeout=60)
    found = re.fullmatch(r"Your Resana code: (\d{6})", code_mail["Subject"])
    assert found is not None, code_mail["Subject"]
    bad = httpx.post(
        f"{base}/data-request",
        json={"otp_id": otp.json()["otp_id"], "code": "000000", "kind": "export"},
    )
    assert bad.status_code == 403
    assert bad.json()["title"] == "The verification code is not valid"
    request = httpx.post(
        f"{base}/data-request",
        json={"otp_id": otp.json()["otp_id"], "code": found.group(1), "kind": "export"},
    )
    assert request.status_code == 200, request.text
    assert request.json()["kind"] == "export"

    def dsr_listed() -> bool:
        items = owner.get("/v1/compliance/dsr")
        rows = items["items"] if isinstance(items, dict) else items
        return any(
            r.get("request_id") == request.json()["request_id"]
            or r.get("id") == request.json()["request_id"]
            for r in rows
        )

    eventually(dsr_listed, 60, 1, "data request visible to the organisation")

    before = len(mailbox.all(email))
    fresh = httpx.post(f"{stack.api}/v1/public/link-requests", json={"email": email.upper()})
    assert fresh.status_code == 202
    assert fresh.json()["message"] == (
        "If we hold any details about you, a preference link has been sent to you."
    )
    eventually(lambda: len(mailbox.all(email)) > before, 60, 1, "fresh preference link sent")
    link_mail = mailbox.find(email, "Your preference link at", timeout=30)
    assert "/p/" in link_mail["Text"]
    unknown = httpx.post(
        f"{stack.api}/v1/public/link-requests", json={"email": "nobody@nowhere.test"}
    )
    assert unknown.status_code == 202
    assert unknown.json()["message"] == fresh.json()["message"]


def test_merge_and_unmerge_keep_provenance_and_contacts(stack: Stack) -> None:
    owner, recruiter = team(stack)
    a = recruiter.post(
        "/v1/talent",
        person("حامد رضایی", f"hamed.{secrets.token_hex(3)}@candidate.test", locale="fa"),
    )
    b_body = person("Hamed Rezaei", f"h.rezaei.{secrets.token_hex(3)}@candidate.test")
    b_body["skills"] = ["go", "kafka"]
    b = recruiter.post("/v1/talent", b_body)
    same = recruiter.api.post(
        f"/v1/talent/{a['id']}/merge",
        json={"other_id": a["id"]},
        headers={"Idempotency-Key": secrets.token_hex(8)},
    )
    assert same.status_code == 422
    merged = recruiter.post(f"/v1/talent/{a['id']}/merge", {"other_id": b["id"]})
    assert merged["survivor_id"] == a["id"]
    assert merged["merged_id"] == b["id"]
    survivor = recruiter.get(f"/v1/talent/{a['id']}")
    assert {"go", "kafka"} <= set(survivor["skills"])
    assert len(recruiter.get(f"/v1/talent/{a['id']}/contacts")["items"]) >= 2
    assert "Two records merged" in timeline_summaries(recruiter, a["id"], "merged")
    again = recruiter.api.post(
        f"/v1/talent/{a['id']}/merge",
        json={"other_id": b["id"]},
        headers={"Idempotency-Key": secrets.token_hex(8)},
    )
    assert again.status_code == 409
    denied = recruiter.api.post(
        f"/v1/talent/{a['id']}/unmerge",
        json={"merge_id": merged["merge_id"]},
        headers={"Idempotency-Key": secrets.token_hex(8)},
    )
    assert denied.status_code == 403
    restored = owner.post(f"/v1/talent/{a['id']}/unmerge", {"merge_id": merged["merge_id"]})
    assert restored["merged_id"] == b["id"]
    assert recruiter.api.get(f"/v1/talent/{b['id']}").status_code == 200
    assert "Merge undone" in timeline_summaries(recruiter, a["id"], "merged")
    ids = {t["id"] for t in recruiter.get("/v1/talent")["items"]}
    assert {a["id"], b["id"]} <= ids


def test_exports_reports_views_saved_searches_and_off_limits(stack: Stack) -> None:
    owner, recruiter = team(stack)
    people = [
        recruiter.post("/v1/talent", person(name, f"{key}.{secrets.token_hex(3)}@candidate.test"))[
            "id"
        ]
        for key, name in (("arash", "Arash Rahimi"), ("mahsa", "Mahsa Yazdani"))
    ]
    pool = pool_of(recruiter, people)
    export = owner.api.post(
        "/v1/exports",
        json={"pool_id": pool, "include_contacts": False},
        headers={"Idempotency-Key": secrets.token_hex(8)},
    )
    assert export.status_code == 202, export.text
    export_id = export.json()["id"]
    ready = eventually(
        lambda: (lambda e: e if e["status"] == "completed" else None)(
            owner.get(f"/v1/exports/{export_id}")
        ),
        90,
        1,
        "export ready",
    )
    assert ready["row_count"] == 2
    assert ready["watermark"]
    download = httpx.get(ready["url"])
    assert download.status_code == 200
    text = download.content.decode("utf-8-sig")
    assert ready["watermark"] in text
    rows = list(csv.reader(io.StringIO(text)))
    assert any("Arash Rahimi" in ",".join(r) for r in rows)
    assert not any("@candidate.test" in ",".join(r) for r in rows)

    for kind in ("sources", "campaigns", "team"):
        report = owner.get(f"/v1/reports/{kind}")
        assert isinstance(report, dict)
        assert report
    assert owner.api.get("/v1/reports/unknown").status_code == 422

    view = recruiter.post(
        "/v1/views", {"name": "Backend Tehran", "page": "talent", "filters": {"city": "tehran"}}
    )
    assert any(v["id"] == view["id"] for v in recruiter.get("/v1/views"))
    assert recruiter.api.delete(f"/v1/views/{view['id']}").status_code == 204
    saved = recruiter.post(
        "/v1/saved-searches",
        {"name": "Go in Tehran", "query_text": "Go developer in Tehran", "alert": "daily"},
    )
    patched = recruiter.api.patch(f"/v1/saved-searches/{saved['id']}", json={"alert": "weekly"})
    assert patched.status_code == 200, patched.text
    assert patched.json()["alert"] == "weekly"
    assert recruiter.api.delete(f"/v1/saved-searches/{saved['id']}").status_code == 204
    entry = owner.post(
        "/v1/off-limits", {"company_name": "Example Client Ltd", "reason": "Active client"}
    )
    assert any(e["id"] == entry["id"] for e in owner.get("/v1/off-limits"))
    assert owner.api.delete(f"/v1/off-limits/{entry['id']}").status_code == 204
