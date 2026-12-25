import time

import httpx
from actors import Mailbox, eventually, join, sign_up
from stack import Stack


def test_signup_login_and_roles(stack: Stack) -> None:
    owner = sign_up(stack, name="Negar Karimi", org="Negareh Agency").login()
    assert owner.org_id.startswith("org_")
    assert "ahanroba.talent:write" in owner.scopes
    assert not any(".ops:" in s for s in owner.scopes)
    verify = Mailbox(stack).find(owner.email, "verify-email")
    assert "verify-email?token=" in verify["Text"]
    assert verify["Subject"] == "Verify your email at Resana"
    me = owner.get("/v1/me")
    assert me["role"] == "owner"
    assert me["org_id"] == owner.org_id
    recruiter = join(stack, owner, name="Sara Ahmadi", role="recruiter")
    assert recruiter.get("/v1/me")["role"] == "recruiter"
    eventually(
        lambda: {m["role"] for m in owner.get("/v1/members")} >= {"owner", "recruiter"},
        30,
        what="membership change to reach Ahanroba",
    )
    viewer = join(stack, owner, name="Mina Sadeghi", role="viewer")
    denied = viewer.api.post("/v1/talent", json={"name_en": "x"}, headers={"Idempotency-Key": "v1"})
    assert denied.status_code == 403
    stranger = sign_up(stack, name="Stranger", org="Another Organization").login()
    cross = httpx.get(
        f"{stack.api}/v1/talent",
        headers={"Authorization": f"Bearer {stranger.token}", "X-Resana-Org": owner.org_id},
    )
    assert cross.status_code == 403


def test_persian_sign_up_gets_persian_core_mail_and_api_texts(stack: Stack) -> None:
    owner = sign_up(
        stack,
        name="نگار کریمی",
        name_en="Negar Karimi",
        org="آژانس نگاره",
        org_en="Negareh Agency",
        locale="fa",
    ).login()
    assert owner.locale == "fa"
    verify = Mailbox(stack).find(owner.email, "verify-email")
    assert verify["Subject"] == "ایمیل‌تان را در رسانا تأیید کنید"
    assert "lang=fa" in verify["Text"]
    missing = owner.api.get("/v1/talent/tal_missing")
    assert missing.status_code == 404
    assert missing.json()["title"] == "پیدا نشد"
    english = owner.speaking("en").api.get("/v1/talent/tal_missing")
    assert english.json()["title"] == "Not found"
    assert owner.get("/v1/settings")["locale"] == "en"


def test_refresh_rotation_grace_and_reuse_detection(stack: Stack) -> None:
    person = sign_up(stack, name="Parisa Jafari", org="Rotation Agency").login()

    def refresh(token: str) -> httpx.Response:
        return httpx.post(
            f"{stack.core}/oauth/token",
            data={
                "grant_type": "refresh_token",
                "refresh_token": token,
                "client_id": "ahanroba-web",
            },
        )

    first = refresh(person.refresh)
    assert first.status_code == 200, first.text
    rotated = first.json()
    assert rotated["refresh_token"] != person.refresh
    racing = refresh(person.refresh)
    assert racing.status_code == 200, racing.text
    me = httpx.get(
        f"{stack.api}/v1/me",
        headers={
            "Authorization": f"Bearer {racing.json()['access_token']}",
            "X-Resana-Org": person.org_id,
        },
    )
    assert me.status_code == 200
    time.sleep(4)
    replay = refresh(person.refresh)
    assert replay.status_code == 400
    assert replay.json()["error"] == "invalid_grant"
    assert refresh(rotated["refresh_token"]).status_code == 400
    assert refresh(racing.json()["refresh_token"]).status_code == 400


def test_revoked_refresh_token_cannot_be_used(stack: Stack) -> None:
    person = sign_up(stack, name="Kian Moradi", org="Sign-out Agency").login()
    revoked = httpx.post(
        f"{stack.core}/oauth/revoke", data={"token": person.refresh, "client_id": "ahanroba-web"}
    )
    assert revoked.status_code == 200
    again = httpx.post(
        f"{stack.core}/oauth/token",
        data={
            "grant_type": "refresh_token",
            "refresh_token": person.refresh,
            "client_id": "ahanroba-web",
        },
    )
    assert again.status_code == 400
