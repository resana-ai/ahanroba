import base64
import json
import time
from datetime import UTC, datetime
from typing import Any

import jwt
import pytest
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi import FastAPI
from fastapi.testclient import TestClient
from hypothesis import given
from hypothesis import strategies as st
from pydantic import BaseModel

from ahanroba_common.auth import Actor, JwtVerifier, Principal, principal_from_claims
from ahanroba_common.crypto import ContactCipher, contact_hash, hash_token, new_token
from ahanroba_common.errors import Problem, install_problem_handlers, register_titles
from ahanroba_common.events import CloudEvent, TalentImported, make_event
from ahanroba_common.health import health_router
from ahanroba_common.pagination import Page, decode_cursor, decode_time_cursor, encode_cursor
from ahanroba_common.telemetry import scrub_pii

pytestmark = pytest.mark.anyio
KEY = base64.b64encode(b"k" * 32).decode()


def test_cipher_round_trip_and_tenant_isolation() -> None:
    cipher = ContactCipher.from_b64(KEY)
    token = cipher.encrypt("org_a", "+989121234567")
    assert token.startswith("v1:")
    assert cipher.decrypt("org_a", token) == "+989121234567"
    with pytest.raises(InvalidTag):
        cipher.decrypt("org_b", token)
    with pytest.raises(ValueError, match="version"):
        cipher.decrypt("org_a", "v0:abc")
    with pytest.raises(ValueError, match="32 bytes"):
        ContactCipher(b"short")


def test_hashes_are_stable_and_keyed() -> None:
    assert contact_hash(b"x" * 32, "email", "a@b.co") == contact_hash(b"x" * 32, "email", "a@b.co")
    assert contact_hash(b"x" * 32, "email", "a@b.co") != contact_hash(b"y" * 32, "email", "a@b.co")
    token = new_token()
    assert len(hash_token(token)) == 64


@given(st.datetimes(timezones=st.just(UTC)), st.text(min_size=1, max_size=30))
def test_cursor_round_trip(created_at: datetime, row_id: str) -> None:
    assert decode_time_cursor(encode_cursor(created_at, row_id)) == (created_at, row_id)


def test_bad_cursor_is_a_problem() -> None:
    with pytest.raises(Problem):
        decode_cursor("!!!")
    with pytest.raises(Problem):
        decode_cursor(base64.urlsafe_b64encode(b'{"a":1}').decode())
    with pytest.raises(Problem):
        decode_time_cursor(encode_cursor("not-a-date"))


def test_problem_handlers_render_rfc9457() -> None:
    register_titles({"teapot": ("قوری", "Teapot")})
    app = FastAPI()
    install_problem_handlers(app)

    class Body(BaseModel):
        n: int

    @app.get("/boom")
    async def boom() -> None:
        raise Problem(418, "teapot", detail="short and stout", extra_field=1)

    @app.post("/validate")
    async def validate(body: Body) -> Body:
        return body

    @app.get("/crash")
    async def crash() -> None:
        raise RuntimeError("x")

    client = TestClient(app, raise_server_exceptions=False)
    resp = client.get("/boom", headers={"Accept-Language": "en"})
    assert resp.status_code == 418
    assert resp.headers["content-type"] == "application/problem+json"
    body = resp.json()
    assert body["type"] == "https://ahanroba.resana.ai/problems/teapot"
    assert body["title"] == "Teapot"
    assert body["code"] == "teapot"
    assert body["extra_field"] == 1
    assert client.get("/boom").json()["title"] == "Teapot"
    assert client.get("/boom", headers={"Accept-Language": "fa"}).json()["title"] == "قوری"
    invalid = client.post("/validate", json={"n": "x"})
    assert invalid.status_code == 422
    assert invalid.json()["errors"][0]["loc"] == ["body", "n"]
    assert client.get("/nope").json()["code"] == "not_found"
    assert client.get("/crash").json()["code"] == "internal_error"


def test_health_router() -> None:

    async def ok() -> None:
        return None

    async def bad() -> None:
        raise RuntimeError

    app = FastAPI()
    app.include_router(health_router({"db": ok}))
    client = TestClient(app)
    assert client.get("/livez").json() == {"status": "ok"}
    assert client.get("/readyz").json() == {"status": "ok", "db": "ok"}
    assert client.get("/metrics").status_code == 200
    app2 = FastAPI()
    app2.include_router(health_router({"db": bad}))
    assert TestClient(app2).get("/readyz").status_code == 503


def test_scrub_pii_redacts_known_keys_and_patterns() -> None:
    event: dict[str, Any] = {
        "event": "x",
        "email": "a@b.co",
        "note": "call +98 912 123 4567 or a@b.co",
        "talent_id": "tal_1",
    }
    out = scrub_pii(None, "info", event)
    assert out["email"] == "[redacted]"
    assert "[phone]" in out["note"]
    assert "[email]" in out["note"]
    assert out["talent_id"] == "tal_1"


def _rsa_jwks() -> tuple[Any, dict[str, Any]]:
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    jwk = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(key.public_key()))
    jwk.update({"kid": "k1", "use": "sig", "alg": "RS256"})
    return (key, {"keys": [jwk]})


async def test_jwt_verifier_accepts_valid_and_rejects_invalid() -> None:
    key, jwks = _rsa_jwks()
    now = int(time.time())
    claims = {
        "sub": "usr_1",
        "iss": "http://idp",
        "aud": "ahanroba",
        "iat": now,
        "exp": now + 60,
        "scope": "a b",
    }
    token = jwt.encode(claims, key, algorithm="RS256", headers={"kid": "k1"})
    verifier = JwtVerifier("http://idp/jwks", "http://idp/", "ahanroba", jwks=jwks)
    got = await verifier.verify(token)
    principal = principal_from_claims(got, token, "org_1")
    assert principal == Principal(sub="usr_1", scopes=frozenset({"a", "b"}), org_id="org_1")
    assert principal.has_scope("a")
    expired = jwt.encode({**claims, "exp": now - 10}, key, algorithm="RS256", headers={"kid": "k1"})
    with pytest.raises(Problem):
        await verifier.verify(expired)
    unknown_kid = jwt.encode(claims, key, algorithm="RS256", headers={"kid": "zz"})
    with pytest.raises(Problem):
        await verifier.verify(unknown_kid)


def test_delegated_organization_cannot_be_overridden() -> None:
    claims = {"sub": "usr_1", "act": {"sub": "resana-core"}, "org_id": "org_1"}
    assert principal_from_claims(claims, "t", None).org_id == "org_1"
    assert principal_from_claims(claims, "t", "org_1").org_id == "org_1"
    with pytest.raises(Problem) as mismatch:
        principal_from_claims(claims, "t", "org_2")
    assert mismatch.value.status == 403
    for malformed in ("", " ", 42, ["org_1"]):
        with pytest.raises(Problem) as invalid:
            principal_from_claims({**claims, "org_id": malformed}, "t", "org_2")
        assert invalid.value.status == 401
    assert principal_from_claims({"sub": "usr_1"}, "t", None).org_id is None
    assert principal_from_claims({"sub": "usr_1"}, "t", "org_2").org_id == "org_2"


def test_delegated_tokens_name_the_agent_run() -> None:
    claims = {
        "sub": "usr_1",
        "azp": "resana-core",
        "scope": "ahanroba.talent:read",
        "act": {"sub": "resana-core", "run": "run_42"},
    }
    principal = principal_from_claims(claims, "t", "org_1")
    assert principal.actor == Actor("resana-core", "run_42")
    assert principal.is_delegated
    assert not principal.is_service
    assert principal.actor.as_meta() == {"via": "resana-core", "agent_run": "run_42"}
    assert principal_from_claims({**claims, "act": {"sub": "ide"}}, "t", None).actor == Actor("ide")
    assert not principal_from_claims({"sub": "usr_1"}, "t", None).is_delegated
    for bad in ("resana-core", {"run": "run_42"}, []):
        with pytest.raises(Problem):
            principal_from_claims({**claims, "act": bad}, "t", None)


def test_page_model() -> None:
    page = Page[int](items=[1, 2], next_cursor=None)
    assert page.model_dump() == {"items": [1, 2], "next_cursor": None, "total": None}


def test_cloud_event_round_trip() -> None:
    event = make_event(
        "ahanroba.talent.imported",
        TalentImported(
            batch_id="imp_1",
            tenant_id="org_1",
            created=1,
            merged=0,
            failed=0,
            unknown_basis=0,
            source_type="cv_upload",
        ),
        tenant_id="org_1",
    )
    assert CloudEvent.from_bytes(event.to_bytes()) == event
    assert event.data["created"] == 1
