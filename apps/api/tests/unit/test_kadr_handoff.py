import base64
import json

import httpx
import pytest

from ahanroba_api.domain.org_settings import OrgSettings
from ahanroba_api.services import kadr
from ahanroba_api.settings import Settings
from ahanroba_common.errors import Problem

pytestmark = pytest.mark.anyio

TOKEN_URL = "http://core.localhost:8080/oauth/token"
KADR = "http://kadr-api.localhost:8100"


def settings(**extra: object) -> Settings:
    return Settings.model_validate(
        {
            "platform_client_secret": "x",
            "sending_domain": "mail.ahanroba.test",
            "contact_master_key": "a" * 44,
            "contact_hash_key": "b" * 48,
            "s3_access_key": "s3",
            "s3_secret_key": "s3-secret",
            "kadr_api_url": KADR,
            "ecosystem_token_url": TOKEN_URL,
            "ecosystem_client_secret": "ahanroba-api-dev-secret",
            **extra,
        }
    )


def connected() -> OrgSettings:
    return OrgSettings(kadr_enabled=True, kadr_org_id="org_kadr_1")


def test_handoff_uses_a_real_name_that_kadr_accepts() -> None:
    assert kadr._transfer_identity(" آ ", " Sara ", " Tehran ") == ("Sara", "Tehran")
    assert kadr._transfer_identity("مهتاب", "Mahtab", "  ") == ("مهتاب", None)
    assert kadr._transfer_identity(None, "Li", "a" * 80) == ("Li", "a" * 80)


@pytest.mark.parametrize(("name", "city"), [(None, None), (" ", None), ("Sara", "a" * 81)])
def test_handoff_reports_incomplete_identity_before_contact_lookup(
    name: str | None, city: str | None
) -> None:
    with pytest.raises(Problem) as error:
        kadr._transfer_identity(name, None, city)
    assert error.value.status == 422
    assert error.value.slug == "validation-error"


def test_kadr_is_reachable_only_when_the_stack_and_the_org_link_are_set() -> None:
    with pytest.raises(Problem) as missing_link:
        kadr.link(settings(), OrgSettings(kadr_enabled=True))
    assert missing_link.value.slug == "kadr-not-connected"
    assert missing_link.value.extra["manual_handoff"] is True
    with pytest.raises(Problem):
        kadr.link(settings(kadr_api_url=None), connected())
    with pytest.raises(Problem) as disabled:
        kadr.link(settings(), OrgSettings(kadr_enabled=False, kadr_org_id="org_kadr_1"))
    assert disabled.value.extra["manual_handoff"] is False
    target = kadr.link(settings(kadr_api_url=f"{KADR}/"), connected())
    assert target.api_url == KADR
    assert target.org_id == "org_kadr_1"


async def test_transfers_use_a_partner_token_with_one_scope_and_the_linked_org() -> None:
    kadr._tokens.clear()
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        if str(request.url) == TOKEN_URL:
            form = dict(x.split("=") for x in request.content.decode().split("&"))
            assert form["scope"] == "kadr.transfers%3Awrite"
            basic = base64.b64decode(request.headers["authorization"].split()[1]).decode()
            assert basic == "ahanroba-api:ahanroba-api-dev-secret"
            return httpx.Response(200, json={"access_token": "partner", "expires_in": 600})
        assert request.headers["authorization"] == "Bearer partner"
        assert request.headers["x-resana-org"] == "org_kadr_1"
        if request.method == "GET":
            return httpx.Response(
                200, json={"items": [{"id": "job_1", "title": "Go", "status": "open"}]}
            )
        body = json.loads(request.content)
        assert body["source"] == {"product": "ahanroba", "ref": "tal_1"}
        assert body["consent_basis"] == "consent"
        return httpx.Response(
            201, json={"application_id": "app_1", "job_id": "job_1", "duplicate": False}
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        client = kadr.KadrClient(kadr.link(settings(), connected()), http)
        jobs = await client.open_jobs()
        result = await client.transfer(
            job_id="job_1",
            candidate={"name": "Shirin", "phone": "+989121234567"},
            ref="tal_1",
            consent_basis="consent",
        )
    assert jobs[0]["id"] == "job_1"
    assert result["application_id"] == "app_1"
    assert sum(1 for r in seen if str(r.url) == TOKEN_URL) == 1


@pytest.mark.parametrize(
    ("status", "slug"),
    [
        (404, "kadr-job-not-found"),
        (409, "kadr-job-closed"),
        (409, "kadr-contact-conflict"),
        (403, "kadr-unavailable"),
        (500, "kadr-unavailable"),
    ],
)
async def test_kadr_answers_become_ahanroba_problems(status: int, slug: str) -> None:
    kadr._tokens.clear()

    def handler(request: httpx.Request) -> httpx.Response:
        if str(request.url) == TOKEN_URL:
            return httpx.Response(200, json={"access_token": "partner", "expires_in": 600})
        if slug == "kadr-contact-conflict":
            return httpx.Response(status, json={"code": "KADR_CONTACT_CONFLICT"})
        return httpx.Response(status, json={"detail": "no"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        client = kadr.KadrClient(kadr.link(settings(), connected()), http)
        with pytest.raises(Problem) as refused:
            await client.transfer(job_id="job_1", candidate={}, ref="tal_1", consent_basis=None)
    assert refused.value.slug == slug
    if status == 403:
        assert not kadr._tokens


async def test_partner_job_search_transmits_cursor_and_rejects_invalid_pages() -> None:
    kadr._tokens.clear()
    responses = [
        {"items": [{"id": "job_1", "title": "نیرو", "status": "paused"}], "next_cursor": "more"},
        {"items": [{"id": "job_2", "title": "نیروی فنی", "status": "open"}], "next_cursor": None},
        {"items": [], "next_cursor": "more"},
        {"items": [{"id": "invalid"}]},
        {"items": [{"id": "job_1", "title": "Closed", "status": "closed"}]},
        {"items": [], "next_cursor": "arbitrary"},
    ]

    def handler(request: httpx.Request) -> httpx.Response:
        if str(request.url) == TOKEN_URL:
            return httpx.Response(200, json={"access_token": "partner", "expires_in": 600})
        assert request.method == "GET"
        assert request.url.path == "/v1/transfers/jobs"
        assert request.headers["x-resana-org"] == "org_kadr_1"
        query = request.url.params
        assert query["q"] == "نیرو"
        assert query["limit"] == "1"
        assert query.get("cursor") == (None if len(responses) == 6 else "more")
        return httpx.Response(200, json=responses.pop(0))

    try:
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
            client = kadr.KadrClient(kadr.link(settings(), connected()), http)
            first = await client.job_page(q="  نیرو ", limit=1)
            assert first.items[0].id == "job_1"
            assert first.next_cursor == "more"
            last = await client.job_page(q="نیرو", limit=1, cursor=first.next_cursor)
            assert last.items[0].id == "job_2"
            assert last.next_cursor is None
            while responses:
                with pytest.raises(Problem) as err:
                    await client.job_page(q="نیرو", limit=1, cursor="more")
                assert err.value.status == 502
        assert not responses
    finally:
        kadr._tokens.clear()


@pytest.mark.parametrize(
    ("job_id", "ref"), [("job_other", "app_1"), ("job_1", "app_" + "a" * 61), ("job_1", " ")]
)
async def test_partner_receipt_must_match_requested_job(job_id: str, ref: str) -> None:
    kadr._tokens.clear()

    def reply(request: httpx.Request) -> httpx.Response:
        if str(request.url) == TOKEN_URL:
            return httpx.Response(200, json={"access_token": "partner", "expires_in": 600})
        return httpx.Response(
            201, json={"application_id": ref, "job_id": job_id, "duplicate": False}
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(reply)) as http:
        client = kadr.KadrClient(kadr.link(settings(), connected()), http)
        with pytest.raises(Problem) as caught:
            await client.transfer(
                job_id="job_1",
                candidate={"name": "Test Person"},
                ref="tal_1",
                consent_basis="consent",
            )
        assert caught.value.status == 502
