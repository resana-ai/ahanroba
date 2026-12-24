import math
from dataclasses import dataclass

import httpx

from resana_core.settings import Settings


class SmsUnavailable(Exception):
    pass


class SmsRejected(Exception):
    pass


@dataclass(frozen=True, slots=True)
class SmsResult:
    provider_ref: str
    status: str
    segments: int


def segments(text: str) -> int:
    unicode = any(ord(ch) > 127 for ch in text)
    single, multi = (70, 67) if unicode else (160, 153)
    if len(text) <= single:
        return 1
    return math.ceil(len(text) / multi)


class Kavenegar:
    def __init__(
        self, settings: Settings, transport: httpx.AsyncBaseTransport | None = None
    ) -> None:
        self._key = (
            settings.kavenegar_api_key.get_secret_value() if settings.kavenegar_api_key else None
        )
        self._sender = settings.kavenegar_sender
        self._base = settings.kavenegar_url.rstrip("/")
        self._client = httpx.AsyncClient(timeout=15, transport=transport)

    @property
    def configured(self) -> bool:
        return bool(self._key)

    async def aclose(self) -> None:
        await self._client.aclose()

    async def send(self, receptor: str, message: str) -> SmsResult:
        if not self._key:
            raise SmsUnavailable("SMS provider is not configured")
        data = {"receptor": receptor, "message": message}
        if self._sender:
            data["sender"] = self._sender
        try:
            resp = await self._client.post(f"{self._base}/{self._key}/sms/send.json", data=data)
        except httpx.HTTPError as exc:
            raise SmsUnavailable(str(exc)) from exc
        body = (
            resp.json()
            if resp.headers.get("content-type", "").startswith("application/json")
            else {}
        )
        status = int((body.get("return") or {}).get("status", resp.status_code))
        if status != 200:
            message_text = str((body.get("return") or {}).get("message", resp.text))
            if status >= 500 or status in {418, 429}:
                raise SmsUnavailable(message_text)
            raise SmsRejected(message_text)
        entry = (body.get("entries") or [{}])[0]
        return SmsResult(
            provider_ref=str(entry.get("messageid", "")), status="sent", segments=segments(message)
        )
