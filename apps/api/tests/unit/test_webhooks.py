from ipaddress import ip_address
from typing import get_args

import pytest

from ahanroba_api.domain.webhooks import (
    RETRY_DELAYS_S,
    SECRET_PREFIX,
    headers,
    new_secret,
    next_delay,
    public_address,
    sign,
    url_problem,
)
from ahanroba_api.schemas.webhooks import SubscribableEvent
from ahanroba_common.events import PUBLIC_EVENTS


def test_signatures_follow_the_standard_webhooks_test_vector() -> None:
    assert (
        sign(
            "whsec_MfKQ9r8GKYqrTwjUPD8ILPZIo2LaLaSw",
            "msg_p5jXN8AQM9LWM0D4loKWxJek",
            1614265330,
            b'{"test": 2432232314}',
        )
        == "v1,g0hM9SsE+OTPJTGt/tmIKtSyZlE3uFJELVlNIOLJ1OE="
    )


def test_a_rotated_secret_signs_with_both_keys_until_the_grace_period_ends() -> None:
    old, new = new_secret(), new_secret()
    sent = headers("evt_1", 1700000000, b"{}", [new, old])
    assert sent["webhook-id"] == "evt_1"
    assert sent["webhook-timestamp"] == "1700000000"
    assert sent["webhook-signature"].split(" ") == [
        sign(new, "evt_1", 1700000000, b"{}"),
        sign(old, "evt_1", 1700000000, b"{}"),
    ]


def test_secrets_are_fresh_and_carry_the_prefix() -> None:
    secrets = {new_secret() for _ in range(50)}
    assert len(secrets) == 50
    assert all(s.startswith(SECRET_PREFIX) and len(s) > 40 for s in secrets)


@pytest.mark.parametrize(
    ("url", "problem"),
    [
        ("https://hooks.example.com/ahanroba", None),
        ("https://hooks.example.com:8443/in?team=1", None),
        ("http://hooks.example.com/ahanroba", "https-required"),
        ("ftp://hooks.example.com/", "https-required"),
        ("https://user:pass@hooks.example.com/", "credentials-in-url"),
        ("https://localhost/hook", "private-address"),
        ("https://intranet/hook", "private-address"),
        ("https://hr.corp.internal/hook", "private-address"),
        ("https://127.0.0.1/hook", "private-address"),
        ("https://10.0.0.8/hook", "private-address"),
        ("https://169.254.169.254/latest/meta-data", "private-address"),
        ("https://[::1]/hook", "private-address"),
        ("https://[::ffff:192.168.1.10]/hook", "private-address"),
        ("https://100.64.0.1/hook", "private-address"),
        ("https://8.8.8.8/hook", None),
        ("https://hooks.example.com:99999/", "invalid-url"),
        ("https:///no-host", "invalid-url"),
    ],
)
def test_only_public_https_urls_are_accepted(url: str, problem: str | None) -> None:
    assert url_problem(url, allow_private=False) == problem


def test_development_may_use_plain_http_on_loopback() -> None:
    assert url_problem("http://127.0.0.1:8099/hook", allow_private=True) is None
    assert url_problem("https://user:pass@127.0.0.1/", allow_private=True) == "credentials-in-url"


def test_mapped_and_reserved_addresses_are_not_public() -> None:
    assert public_address(ip_address("93.184.216.34"))
    assert public_address(ip_address("2606:2800:220:1:248:1893:25c8:1946"))
    for private in ("::ffff:10.1.2.3", "fd00::1", "224.0.0.1", "0.0.0.0", "192.0.2.1"):
        assert not public_address(ip_address(private))


def test_retries_back_off_and_then_stop() -> None:
    delays = [next_delay(n) for n in range(1, len(RETRY_DELAYS_S) + 2)]
    assert delays[:-1] == list(RETRY_DELAYS_S)
    assert delays[-1] is None
    assert delays[:-1] == sorted(delays[:-1])
    assert next_delay(0) is None
    assert sum(RETRY_DELAYS_S) > 24 * 3600


def test_every_public_event_can_be_subscribed_to() -> None:
    assert set(get_args(SubscribableEvent)) == set(PUBLIC_EVENTS)
