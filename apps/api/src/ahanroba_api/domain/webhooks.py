import base64
import hashlib
import hmac
import os
from collections.abc import Sequence
from datetime import timedelta
from ipaddress import IPv4Address, IPv6Address, ip_address
from urllib.parse import urlsplit

from ahanroba_common.events import PUBLIC_EVENTS

TEST_EVENT = "ahanroba.webhook.test"
EVENT_TYPES: tuple[str, ...] = (*PUBLIC_EVENTS, TEST_EVENT)
SECRET_PREFIX = "whsec_"  # noqa: S105 - the Standard Webhooks key prefix, not a secret
# Waits after each failed attempt; when they run out the delivery is marked failed.
RETRY_DELAYS_S = (5, 60, 300, 1800, 7200, 18000, 36000, 36000)
DISABLE_AFTER = timedelta(days=3)
PREVIOUS_SECRET_GRACE = timedelta(hours=24)
MAX_ENDPOINTS = 10
PRIVATE_SUFFIXES = (".localhost", ".local", ".internal", ".lan", ".home.arpa")


def new_secret() -> str:
    return SECRET_PREFIX + base64.b64encode(os.urandom(32)).decode()


def sign(secret: str, msg_id: str, timestamp: int, body: bytes) -> str:
    key = base64.b64decode(secret.removeprefix(SECRET_PREFIX))
    content = f"{msg_id}.{timestamp}.".encode() + body
    digest = hmac.new(key, content, hashlib.sha256).digest()
    return "v1," + base64.b64encode(digest).decode()


def headers(msg_id: str, timestamp: int, body: bytes, secrets: Sequence[str]) -> dict[str, str]:
    return {
        "content-type": "application/json",
        "user-agent": "Ahanroba-Webhooks/1",
        "webhook-id": msg_id,
        "webhook-timestamp": str(timestamp),
        "webhook-signature": " ".join(sign(s, msg_id, timestamp, body) for s in secrets),
    }


def next_delay(attempts: int) -> int | None:
    return RETRY_DELAYS_S[attempts - 1] if 0 < attempts <= len(RETRY_DELAYS_S) else None


def public_address(ip: IPv4Address | IPv6Address) -> bool:
    if isinstance(ip, IPv6Address) and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped
    return ip.is_global and not ip.is_multicast


def url_problem(url: str, *, allow_private: bool) -> str | None:
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError:
        return "invalid-url"
    if parts.scheme != "https" and not (allow_private and parts.scheme == "http"):
        return "https-required"
    host = (parts.hostname or "").rstrip(".").lower()
    if not host or (port is not None and not 0 < port < 65536):
        return "invalid-url"
    if parts.username or parts.password:
        return "credentials-in-url"
    if allow_private:
        return None
    try:
        literal = ip_address(host)
    except ValueError:
        literal = None
    if literal is not None and not public_address(literal):
        return "private-address"
    if host == "localhost" or host.endswith(PRIVATE_SUFFIXES) or "." not in host:
        return "private-address"
    return None
