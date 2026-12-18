"""The services a company connected in the shared Resana Core's integrations hub (its GitHub,
its messengers), reached the way the hand-over to Kadr reaches Kadr: as a partner product, with
Ahanroba's partner client and the organisation link of the org settings.

Nothing here is needed for Ahanroba to work. Without the stack, without the organisation link or
without a connection in the hub, every call answers None and the caller carries on.
"""

import time
from dataclasses import dataclass
from typing import Any

import httpx
import structlog

from ahanroba_api.domain.org_settings import OrgSettings
from ahanroba_api.settings import Settings
from ahanroba_common.paths import segment

log = structlog.get_logger()

SCOPE = "platform"
TIMEOUT = 15.0
_tokens: dict[tuple[str, str], tuple[str, float]] = {}


@dataclass(frozen=True)
class HubLink:
    api_url: str
    token_url: str
    client_id: str
    client_secret: str
    org_id: str


def link(settings: Settings, org: OrgSettings) -> HubLink | None:
    secret = settings.ecosystem_client_secret.get_secret_value()
    if not (org.kadr_org_id and settings.ecosystem_token_url and secret):
        return None
    base = settings.ecosystem_token_url.split("/oauth/", 1)[0].rstrip("/")
    return HubLink(
        api_url=f"{base}/platform/v1",
        token_url=settings.ecosystem_token_url,
        client_id=settings.ecosystem_client_id,
        client_secret=secret,
        org_id=org.kadr_org_id,
    )


class HubClient:
    def __init__(self, target: HubLink, http: httpx.AsyncClient | None = None) -> None:
        self.target = target
        self._http = http

    async def _token(self, http: httpx.AsyncClient) -> str | None:
        key = (self.target.token_url, self.target.client_id)
        cached = _tokens.get(key)
        if cached and cached[1] > time.monotonic():
            return cached[0]
        try:
            res = await http.post(
                self.target.token_url,
                data={"grant_type": "client_credentials", "scope": SCOPE},
                auth=(self.target.client_id, self.target.client_secret),
            )
        except httpx.HTTPError as exc:
            log.info("hub_unreachable", step="token", error=type(exc).__name__)
            return None
        if res.status_code != 200:
            log.info("hub_refused", step="token", status=res.status_code)
            return None
        body = res.json()
        token = str(body["access_token"])
        _tokens[key] = (token, time.monotonic() + max(int(body.get("expires_in", 300)) - 60, 30))
        return token

    async def call(
        self,
        provider: str,
        action: str,
        arguments: dict[str, Any],
        *,
        key: str | None = None,
    ) -> dict[str, Any] | None:
        """One action of a connected service; None when it is not connected or did not answer."""
        if segment(provider) is None or segment(action) is None:
            return None
        own = self._http is None
        http = self._http or httpx.AsyncClient(timeout=TIMEOUT)
        try:
            token = await self._token(http)
            if token is None:
                return None
            headers = {"Authorization": f"Bearer {token}", "X-Resana-Org": self.target.org_id}
            if key:
                headers["Idempotency-Key"] = key
            path = f"/integrations/providers/{segment(provider)}/actions/{segment(action)}"
            try:
                res = await http.post(
                    f"{self.target.api_url}{path}",
                    json={"arguments": arguments},
                    headers=headers,
                )
            except httpx.HTTPError as exc:
                log.info("hub_unreachable", step="call", error=type(exc).__name__)
                return None
        finally:
            if own:
                await http.aclose()
        if res.status_code in (401, 403):
            _tokens.pop((self.target.token_url, self.target.client_id), None)
        if res.status_code != 200:
            log.info("hub_refused", provider=provider, action=action, status=res.status_code)
            return None
        return dict(res.json().get("result") or {})


async def call(
    settings: Settings,
    org: OrgSettings,
    provider: str,
    action: str,
    arguments: dict[str, Any],
    *,
    key: str | None = None,
) -> dict[str, Any] | None:
    target = link(settings, org)
    if target is None:
        return None
    return await HubClient(target).call(provider, action, arguments, key=key)
