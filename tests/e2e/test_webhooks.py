import json
import secrets
import threading
from collections.abc import Iterator
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

import pytest
from actors import Persona, eventually, sign_up
from stack import Stack
from test_campaigns import person, pool_of, team

from ahanroba_api.domain.webhooks import sign

STAGE = "ahanroba.pool.stage_changed"


@dataclass
class Receiver:
    url: str = ""
    statuses: list[int] = field(default_factory=list)
    received: list[dict[str, Any]] = field(default_factory=list)

    def of(self, type_: str) -> list[dict[str, Any]]:
        return [r for r in self.received if r["body"]["type"] == type_]


@pytest.fixture
def receiver() -> Iterator[Receiver]:
    state = Receiver()

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            raw = self.rfile.read(int(self.headers.get("content-length", "0")))
            state.received.append(
                {"headers": {k.lower(): v for k, v in self.headers.items()}, "raw": raw}
                | {"body": json.loads(raw)}
            )
            self.send_response(state.statuses.pop(0) if state.statuses else 200)
            self.send_header("content-length", "0")
            self.end_headers()

        def log_message(self, *args: object) -> None:
            return

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    state.url = f"http://127.0.0.1:{server.server_port}/hooks/ahanroba"
    try:
        yield state
    finally:
        server.shutdown()
        server.server_close()


def signed_by(request: dict[str, Any], secret: str) -> bool:
    h = request["headers"]
    expected = sign(secret, h["webhook-id"], int(h["webhook-timestamp"]), request["raw"])
    return expected in h["webhook-signature"].split(" ")


def move(persona: Persona, pool: str, ref: str, stage: str) -> None:
    moved = persona.post(f"/v1/pools/{pool}/members/stage", {"talent_refs": [ref], "stage": stage})
    assert moved["moved"] == [ref]


def test_subscribed_events_arrive_signed_and_survive_a_secret_rotation(
    stack: Stack, receiver: Receiver
) -> None:
    owner, recruiter = team(stack)
    created = owner.post(
        "/v1/webhooks",
        {"url": receiver.url, "description": "ATS sync", "event_types": [STAGE]},
    )
    secret = created["secret"]
    assert secret.startswith("whsec_")
    assert created["secret_hint"] == "…" + secret[-4:]
    listed = owner.get("/v1/webhooks")
    assert [w["id"] for w in listed] == [created["id"]]
    assert "secret" not in listed[0]

    talent = recruiter.post(
        "/v1/talent", person("Hamid Rostami", f"hamid.{secrets.token_hex(3)}@candidate.test")
    )["id"]
    pool = pool_of(recruiter, [talent], name="Data team")
    move(recruiter, pool, talent, "interested")
    first = eventually(lambda: receiver.of(STAGE), 60, 0.5, "the stage change is delivered")[0]
    assert signed_by(first, secret)
    assert first["headers"]["webhook-id"] == first["body"]["id"]
    assert first["headers"]["content-type"] == "application/json"
    assert first["body"]["tenantid"] == owner.org_id
    assert first["body"]["data"] | {"changed_at": None} == {
        "pool_id": pool,
        "tenant_id": owner.org_id,
        "talent_ref": talent,
        "from_stage": "new",
        "to_stage": "interested",
        "changed_by": recruiter.user_id,
        "reason": "manual",
        "changed_at": None,
    }
    log = eventually(
        lambda: [
            d
            for d in owner.get(f"/v1/webhooks/{created['id']}/deliveries")["items"]
            if d["status"] == "delivered"
        ],
        30,
        0.5,
        "the delivery log shows it",
    )
    assert log[0]["attempts"] == 1
    assert log[0]["last_status_code"] == 200

    ping = owner.post(f"/v1/webhooks/{created['id']}/test")
    assert ping["event_type"] == "ahanroba.webhook.test"
    test = eventually(lambda: receiver.of("ahanroba.webhook.test"), 30, 0.5, "test ping")[0]
    assert signed_by(test, secret)

    rotated = owner.post(f"/v1/webhooks/{created['id']}/rotate-secret")
    assert rotated["secret"] != secret
    assert rotated["previous_secret_expires_at"]
    move(recruiter, pool, talent, "not_now")
    second = eventually(lambda: receiver.of(STAGE)[1:], 60, 0.5, "the next change")[0]
    assert signed_by(second, rotated["secret"])
    assert signed_by(second, secret)
    assert len(second["headers"]["webhook-signature"].split(" ")) == 2

    other = recruiter.post(
        "/v1/talent", person("Mina Ebrahimi", f"mina.{secrets.token_hex(3)}@candidate.test")
    )["id"]
    recruiter.post(f"/v1/pools/{pool}/members", {"talent_refs": [other]})
    assert all(r["body"]["type"] in {STAGE, "ahanroba.webhook.test"} for r in receiver.received)


def test_failures_are_retried_and_a_gone_receiver_turns_the_webhook_off(
    stack: Stack, receiver: Receiver
) -> None:
    owner, recruiter = team(stack)
    rejected = owner.api.post(
        "/v1/webhooks",
        json={"url": "https://user:pw@hooks.example.com/x", "event_types": [STAGE]},
        headers={"Idempotency-Key": secrets.token_hex(8)},
    )
    assert rejected.status_code == 422
    assert [e["loc"] for e in rejected.json()["errors"]] == [["body", "url"]]
    denied = recruiter.api.get("/v1/webhooks")
    assert denied.status_code == 403

    hook = owner.post("/v1/webhooks", {"url": receiver.url, "event_types": [STAGE]})
    receiver.statuses.extend([500])
    talent = recruiter.post(
        "/v1/talent", person("Nasrin Karimi", f"nasrin.{secrets.token_hex(3)}@candidate.test")
    )["id"]
    pool = pool_of(recruiter, [talent], name="Retries")
    move(recruiter, pool, talent, "contacted")
    eventually(lambda: len(receiver.of(STAGE)) >= 2, 60, 0.5, "a 500 is retried")
    first, again = receiver.of(STAGE)[:2]
    assert first["headers"]["webhook-id"] == again["headers"]["webhook-id"]
    delivered = eventually(
        lambda: [
            d
            for d in owner.get(f"/v1/webhooks/{hook['id']}/deliveries")["items"]
            if d["status"] == "delivered"
        ],
        30,
        0.5,
        "delivered on the retry",
    )[0]
    assert delivered["attempts"] == 2

    receiver.statuses.extend([410])
    move(recruiter, pool, talent, "interested")
    eventually(
        lambda: owner.get(f"/v1/webhooks/{hook['id']}")["enabled"] is False,
        60,
        0.5,
        "410 Gone turns the webhook off",
    )
    state = owner.api.get(f"/v1/webhooks/{hook['id']}")
    assert state.json()["disabled_reason"] == "gone"
    notes = [n for n in owner.get("/v1/notifications", limit=50) if n["kind"] == "webhook_disabled"]
    assert notes
    assert "127.0.0.1" in notes[0]["title"]
    failed = owner.get(f"/v1/webhooks/{hook['id']}/deliveries", status="failed")["items"]
    assert len(failed) == 1

    count = len(receiver.of(STAGE))
    enabled = owner.api.patch(
        f"/v1/webhooks/{hook['id']}",
        json={"enabled": True},
        headers={"If-Match": state.headers["etag"]},
    )
    assert enabled.status_code == 200, enabled.text
    assert enabled.json()["disabled_reason"] is None
    owner.post(f"/v1/webhooks/{hook['id']}/deliveries/{failed[0]['id']}/retry")
    eventually(lambda: len(receiver.of(STAGE)) == count + 1, 60, 0.5, "a failed delivery is resent")
    resent = receiver.of(STAGE)[-1]
    assert resent["body"]["data"]["to_stage"] == "interested"


def test_webhooks_belong_to_one_organisation(stack: Stack, receiver: Receiver) -> None:
    owner, _ = team(stack)
    hook = owner.post("/v1/webhooks", {"url": receiver.url, "event_types": [STAGE]})
    stranger = sign_up(stack, name="Other Owner", org=f"Other {secrets.token_hex(2)}").login()
    assert stranger.get("/v1/webhooks") == []
    assert stranger.api.get(f"/v1/webhooks/{hook['id']}").status_code == 404
    assert stranger.api.delete(f"/v1/webhooks/{hook['id']}").status_code == 404
    assert owner.get(f"/v1/webhooks/{hook['id']}")["id"] == hook["id"]
