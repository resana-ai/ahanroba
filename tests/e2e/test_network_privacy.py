import re
import secrets
from datetime import UTC, datetime, timedelta

import httpx
from actors import Mailbox, eventually, sign_up
from stack import Stack

from ahanroba_common.normalize import to_latin_digits


def test_network_search_contact_request_and_consent(stack: Stack) -> None:
    tag = secrets.token_hex(3)
    headline = f"Senior DevOps engineer {tag}"
    seeker = sign_up(stack, name="Sara Ahmadi", kind="candidate")
    resp = seeker.form(
        "/me/profile",
        {
            "headline": headline,
            "city": "Tehran",
            "experience_years": "6",
            "skills": "Kubernetes, Docker, Terraform, AWS",
            "industries": "fintech",
            "summary": "Six years of cloud infrastructure and CI/CD in fintech.",
            "remote_ok": "1",
            "discoverable": "1",
            "visible_fields": [
                "headline",
                "city",
                "experience_years",
                "skills",
                "industries",
                "summary",
            ],
        },
    )
    assert resp.status_code == 303
    owner = sign_up(stack, name="Negin Asadi", org=f"Talent Agency {tag}").login()

    def found() -> dict[str, object] | None:
        result = owner.api.post(
            "/v1/search", json={"query": "devops engineer kubernetes cloud", "scope": "network"}
        )
        assert result.status_code == 200, result.text
        items = result.json()["network"]["items"]
        return next((i for i in items if i["headline"] == headline), None)

    hit = eventually(found, 60, 2, "network profile discoverable")
    assert "name" not in str(hit.keys())
    profile_id = str(hit["network_ref"]).removeprefix("network:")
    viewed = owner.get(f"/v1/network/profiles/{profile_id}")
    assert viewed["charged"] is True
    assert viewed["headline"] == headline
    request = owner.post(
        "/v1/network/contact-requests",
        {
            "profile_id": profile_id,
            "message": "Hi, would you be open to a chat about a DevOps role on our team?",
        },
    )
    assert request["status"] == "pending"
    duplicate = owner.api.post(
        "/v1/network/contact-requests",
        json={"profile_id": profile_id, "message": "Hello again"},
        headers={"Idempotency-Key": secrets.token_hex(8)},
    )
    assert duplicate.status_code == 409
    assert duplicate.json()["title"] == "An open or recently declined request exists"
    invite = Mailbox(stack).find(seeker.email, "/me/requests")
    assert "DevOps" in invite["Text"]
    assert invite["Subject"].endswith("wants to talk to you on Resana")
    page = seeker.page("/me/requests").text
    conversation = re.search(r'id="(cnv_[0-9A-Z]+)"', page)
    assert conversation is not None
    accepted = seeker.form(
        f"/me/requests/{conversation.group(1)}/accept", {}, source="/me/requests"
    )
    assert accepted.status_code == 303

    def granted() -> dict[str, object] | None:
        current: dict[str, object] = owner.get(f"/v1/network/contact-requests/{request['id']}")
        return current if current["status"] == "accepted" and current.get("talent_id") else None

    done = eventually(granted, 60, 1, "consent reached Ahanroba")
    talent = owner.get(f"/v1/talent/{done['talent_id']}")
    assert talent["display_name"] == "Sara Ahmadi"
    assert talent["primary_basis"] == "explicit_consent"
    assert talent["provenance"][0]["source_type"] == "resana_network"
    assert talent["provenance"][0]["description"] == "Accepted a contact request on Resana"
    timeline = owner.get(f"/v1/talent/{done['talent_id']}/timeline")["items"]
    assert "Contact request accepted" in [e["summary"] for e in timeline]
    notice = next(
        n for n in owner.get("/v1/notifications") if n["kind"] == "contact_request_accepted"
    )
    assert notice["title"] == "Your contact request was accepted"
    assert notice["link"] == f"/talent/{done['talent_id']}"
    seeker.form(f"/me/requests/{conversation.group(1)}/revoke", {}, source="/me/requests")
    eventually(
        lambda: owner.get(f"/v1/talent/{done['talent_id']}").get("resana_profile_ref") is None,
        60,
        1,
        "consent revoked",
    )


def test_data_subject_deletion_through_resana_privacy_portal(stack: Stack) -> None:
    owner = sign_up(stack, name="Negar", org=f"Talent Agency {secrets.token_hex(2)}").login()
    email = f"subject.{secrets.token_hex(3)}@candidate.test"
    talent = owner.post(
        "/v1/talent",
        {
            "name_en": "Kaveh Salehi",
            "headline": "Data analyst",
            "contacts": [{"type": "email", "value": email}],
            "provenance": {
                "source_type": "cv_upload",
                "lawful_basis": "candidate_submitted",
                "collected_at": (datetime.now(UTC) - timedelta(days=10)).isoformat(),
                "evidence_ref": "inbox",
            },
        },
    )
    portal = httpx.Client(base_url=stack.core, timeout=60)
    html = portal.get("/privacy").text
    assert "Your data at Resana" in html
    csrf = re.search(r'name="csrf" value="([^"]+)"', html)
    assert csrf is not None
    step = portal.post("/privacy", data={"csrf": csrf.group(1), "contact": email})
    assert step.status_code == 200, step.text[:400]
    otp_id = re.search(r'name="otp_id" value="([^"]+)"', step.text)
    assert otp_id is not None
    code_mail = Mailbox(stack).find(email, "Resana code")
    code = re.fullmatch(r"Your Resana code: (\d{6})", code_mail["Subject"])
    assert code is not None, code_mail["Subject"]
    done = portal.post(
        "/privacy/verify",
        data={
            "csrf": csrf.group(1),
            "otp_id": otp_id.group(1),
            "code": code.group(1),
            "kind": "delete",
        },
    )
    assert done.status_code == 200
    assert "alert ok" in done.text
    eventually(
        lambda: owner.api.get(f"/v1/talent/{talent['id']}").status_code == 404,
        90,
        1,
        "record deleted by DSR",
    )
    result = Mailbox(stack).find(email, "Your data was deleted", timeout=60)
    assert result["Subject"] == "The result of your data request at Resana"


def test_privacy_portal_speaks_persian_when_asked(stack: Stack) -> None:
    owner = sign_up(stack, name="Negar", org=f"Talent Agency {secrets.token_hex(2)}").login()
    email = f"subject.{secrets.token_hex(3)}@candidate.test"
    talent = owner.post(
        "/v1/talent",
        {
            "name_fa": "کاوه صالحی",
            "headline": "تحلیل‌گر داده",
            "contacts": [{"type": "email", "value": email}],
            "provenance": {
                "source_type": "cv_upload",
                "lawful_basis": "candidate_submitted",
                "collected_at": (datetime.now(UTC) - timedelta(days=10)).isoformat(),
                "evidence_ref": "inbox",
            },
        },
    )
    portal = httpx.Client(base_url=stack.core, timeout=60, headers={"Accept-Language": "fa"})
    html = portal.get("/privacy").text
    assert "داده‌های شما در رسانا" in html
    csrf = re.search(r'name="csrf" value="([^"]+)"', html)
    assert csrf is not None
    step = portal.post("/privacy", data={"csrf": csrf.group(1), "contact": email})
    assert step.status_code == 200, step.text[:400]
    otp_id = re.search(r'name="otp_id" value="([^"]+)"', step.text)
    assert otp_id is not None
    code_mail = Mailbox(stack).find(email, "کد تأیید رسانا")
    code = re.fullmatch(r"کد تأیید رسانا: ([0-9۰-۹]{6})", code_mail["Subject"])
    assert code is not None, code_mail["Subject"]
    done = portal.post(
        "/privacy/verify",
        data={
            "csrf": csrf.group(1),
            "otp_id": otp_id.group(1),
            "code": to_latin_digits(code.group(1)),
            "kind": "delete",
        },
    )
    assert done.status_code == 200
    assert "alert ok" in done.text
    eventually(
        lambda: owner.api.get(f"/v1/talent/{talent['id']}").status_code == 404,
        90,
        1,
        "record deleted by DSR",
    )
    result = Mailbox(stack).find(email, "حذف شد", timeout=60)
    assert result["Subject"] == "نتیجه‌ی درخواست داده‌ی شما در رسانا"
