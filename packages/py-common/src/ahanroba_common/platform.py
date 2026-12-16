import json
from collections.abc import Sequence
from typing import Any, Protocol

import httpx
import structlog

from ahanroba_common.metrics import AI_CALLS
from ahanroba_common.paths import segment

log = structlog.get_logger()


class TokenProvider(Protocol):
    async def token(self) -> str: ...


class CoreUnavailable(Exception):
    """``status``: what Core answered, when it answered at all."""

    def __init__(self, message: str, status: int | None = None) -> None:
        super().__init__(message)
        self.status = status


class CoreError(Exception):
    def __init__(self, status: int, body: Any) -> None:
        super().__init__(f"core returned {status}")
        self.status = status
        self.body = body


def _seg(value: str) -> str:
    """One identifier inside an address; anything else is answered like an unknown one."""
    found = segment(value)
    if found is None:
        raise CoreError(404, {"code": "not-found"})
    return found


class PlatformClient:
    def __init__(
        self,
        base_url: str,
        tokens: TokenProvider,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
        timeout: float = 8.0,
        ai_timeout: float = 30.0,
    ) -> None:
        self._base = base_url.rstrip("/")
        self._tokens = tokens
        self._client = httpx.AsyncClient(base_url=self._base, transport=transport, timeout=timeout)
        self._ai_timeout = ai_timeout

    async def aclose(self) -> None:
        await self._client.aclose()

    async def _request(
        self,
        method: str,
        path: str,
        *,
        json: Any = None,
        params: dict[str, Any] | None = None,
        files: Any = None,
        data: Any = None,
        request_timeout: float | None = None,
        token: str | None = None,
        org_id: str | None = None,
        idempotency_key: str | None = None,
    ) -> Any:
        try:
            headers = {"Authorization": f"Bearer {token or await self._tokens.token()}"}
        except httpx.HTTPError as exc:  # our own sign-in: says nothing about the call
            raise CoreUnavailable(path) from exc
        if org_id:
            headers["X-Resana-Org"] = org_id
        if idempotency_key:
            headers["Idempotency-Key"] = idempotency_key
        attempts = 2 if method == "GET" else 1
        last_exc: Exception | None = None
        status: int | None = None
        for _ in range(attempts):
            try:
                resp = await self._client.request(
                    method,
                    path,
                    json=json,
                    params={k: v for k, v in (params or {}).items() if v is not None},
                    files=files,
                    data=data,
                    headers=headers,
                    timeout=request_timeout or httpx.USE_CLIENT_DEFAULT,
                )
            except httpx.HTTPError as exc:
                last_exc, status = exc, None
                continue
            if resp.status_code >= 500:
                status = resp.status_code
                last_exc = CoreUnavailable(f"{method} {path} -> {resp.status_code}")
                continue
            if resp.status_code >= 400:
                body = (
                    resp.json()
                    if resp.headers.get("content-type", "").endswith("json")
                    else resp.text
                )
                raise CoreError(resp.status_code, body)
            if resp.status_code == 204 or not resp.content:
                return {}
            return resp.json()
        log.warning("core_unavailable", path=path, error=type(last_exc).__name__)
        raise CoreUnavailable(path, status) from last_exc

    async def authz_check(self, user_id: str, org_id: str) -> dict[str, Any]:
        result: dict[str, Any] = await self._request(
            "POST", "/authz/check", json={"user": user_id, "org": org_id, "relation": "member"}
        )
        return result

    async def org_members(self, org_id: str) -> list[dict[str, Any]]:
        body = await self._request("GET", f"/orgs/{_seg(org_id)}/members", org_id=org_id)
        return list(body.get("items", []))

    async def org(self, org_id: str) -> dict[str, Any]:
        result: dict[str, Any] = await self._request("GET", f"/orgs/{_seg(org_id)}", org_id=org_id)
        return result

    async def notify(self, payload: dict[str, Any], *, org_id: str, key: str) -> None:
        await self._request(
            "POST", "/notifications", json=payload, org_id=org_id, idempotency_key=key
        )

    async def resume_enrollment(
        self, sequence_id: str, enrollment_id: str, not_before: str | None, *, org_id: str
    ) -> None:
        await self._request(
            "POST",
            f"/sequences/{_seg(sequence_id)}/enrollments/{_seg(enrollment_id)}/resume",
            json={"not_before": not_before},
            org_id=org_id,
        )

    async def entitlements(self, org_id: str, user_id: str | None = None) -> dict[str, Any]:
        result: dict[str, Any] = await self._request(
            "GET", "/entitlements", params={"org_id": org_id, "user_id": user_id}, org_id=org_id
        )
        return result

    async def report_usage(self, org_id: str, unit: str, quantity: int, key: str) -> None:
        await self._request(
            "POST",
            "/usage",
            json={"org_id": org_id, "unit": unit, "quantity": quantity},
            org_id=org_id,
            idempotency_key=key,
        )

    async def send_otp(
        self, destination: str, channel: str, purpose: str, bound_hash: str, locale: str = "en"
    ) -> str:
        body = await self._request(
            "POST",
            "/otp",
            json={
                "destination": destination,
                "channel": channel,
                "purpose": purpose,
                "bound_hash": bound_hash,
                "locale": locale,
            },
        )
        return str(body["otp_id"])

    async def verify_otp(self, otp_id: str, code: str) -> bool:
        body = await self._request("POST", f"/otp/{_seg(otp_id)}/verify", json={"code": code})
        return bool(body.get("verified"))

    async def dsr_result(self, dsr_id: str, result: dict[str, Any]) -> None:
        await self._request("POST", f"/dsr/{_seg(dsr_id)}/result", json=result)

    async def send_message(
        self, payload: dict[str, Any], *, org_id: str, key: str
    ) -> dict[str, Any]:
        result: dict[str, Any] = await self._request(
            "POST", "/messages", json=payload, org_id=org_id, idempotency_key=key
        )
        return result

    async def get_message(self, message_id: str, *, org_id: str) -> dict[str, Any]:
        result: dict[str, Any] = await self._request(
            "GET", f"/messages/{_seg(message_id)}", org_id=org_id
        )
        return result

    async def create_sequence(
        self, payload: dict[str, Any], *, org_id: str, key: str
    ) -> dict[str, Any]:
        result: dict[str, Any] = await self._request(
            "POST", "/sequences", json=payload, org_id=org_id, idempotency_key=key
        )
        return result

    async def update_sequence(self, sequence_id: str, status: str, *, org_id: str) -> None:
        await self._request(
            "PATCH", f"/sequences/{_seg(sequence_id)}", json={"status": status}, org_id=org_id
        )

    async def stop_enrollment(
        self, sequence_id: str, enrollment_id: str, reason: str, *, org_id: str
    ) -> None:
        await self._request(
            "POST",
            f"/sequences/{_seg(sequence_id)}/enrollments/{_seg(enrollment_id)}/stop",
            json={"reason": reason},
            org_id=org_id,
        )

    async def suppress(self, org_id: str, channel: str, contact_hash: str, reason: str) -> None:
        await self._request(
            "POST",
            "/suppressions",
            json={
                "org_id": org_id,
                "channel": channel,
                "contact_hash": contact_hash,
                "reason": reason,
            },
            org_id=org_id,
        )

    async def connections(self, org_id: str, kind: str = "mailbox") -> list[dict[str, Any]]:
        body = await self._request("GET", "/connections", params={"kind": kind}, org_id=org_id)
        return list(body.get("items", []))

    async def scan_file(self, name: str, content: bytes) -> str:
        body = await self._request("POST", "/files/scan", files={"file": (name, content)})
        return str(body.get("verdict", "clean"))

    async def chat_json(
        self,
        prompt_id: str,
        variables: dict[str, Any],
        *,
        org_id: str | None = None,
        locale: str = "en",
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        content, meta = await self.chat(prompt_id, variables, org_id=org_id, locale=locale)
        return (content, dict(meta["usage"]))

    async def chat(
        self,
        prompt_id: str,
        variables: dict[str, Any],
        *,
        org_id: str | None = None,
        locale: str = "en",
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        try:
            body = await self._request(
                "POST",
                "/ai/chat/completions",
                json={
                    "prompt_id": prompt_id,
                    "variables": variables,
                    "response_format": {"type": "json_object"},
                    "locale": locale,
                    "timeout_seconds": max(1, self._ai_timeout - 5),
                },
                org_id=org_id,
                request_timeout=self._ai_timeout,
            )
        except CoreUnavailable:
            AI_CALLS.labels(prompt_id, "unavailable").inc()
            raise
        except CoreError:
            AI_CALLS.labels(prompt_id, "rejected").inc()
            raise
        try:
            content = json.loads(body["choices"][0]["message"]["content"])
        except (KeyError, IndexError, ValueError) as exc:
            AI_CALLS.labels(prompt_id, "unusable").inc()
            raise CoreUnavailable("ai returned an unusable completion") from exc
        AI_CALLS.labels(prompt_id, "ok").inc()
        return (content, {"model": body.get("model"), "usage": dict(body.get("usage", {}))})

    async def embeddings(self, texts: Sequence[str]) -> list[list[float]]:
        body = await self._request(
            "POST", "/ai/embeddings", json={"input": list(texts)}, request_timeout=self._ai_timeout
        )
        return [list(map(float, d["embedding"])) for d in body["data"]]

    async def rerank(
        self, query: str, documents: Sequence[str], top_n: int | None = None
    ) -> list[tuple[int, float]]:
        body = await self._request(
            "POST",
            "/ai/rerank",
            json={"query": query, "documents": list(documents), "top_n": top_n},
            request_timeout=self._ai_timeout,
        )
        return [(int(r["index"]), float(r["relevance_score"])) for r in body["results"]]

    async def parse_document(self, name: str, content: bytes) -> dict[str, Any]:
        result: dict[str, Any] = await self._request(
            "POST",
            "/documents/parse",
            files={"file": (name, content)},
            data={"retain": "false"},
            request_timeout=self._ai_timeout,
        )
        return result

    async def normalize_skills(self, skills: Sequence[str]) -> list[dict[str, Any]]:
        body = await self._request("POST", "/skills/normalize", json={"skills": list(skills)})
        return list(body.get("items", []))

    async def match_score(
        self, requirements: dict[str, Any], candidate: dict[str, Any]
    ) -> dict[str, Any]:
        result: dict[str, Any] = await self._request(
            "POST", "/match/score", json={"requirements": requirements, "candidate": candidate}
        )
        return result

    async def search_talent(self, params: dict[str, Any], *, org_id: str) -> dict[str, Any]:
        result: dict[str, Any] = await self._request(
            "GET", "/search/talent", params=params, org_id=org_id
        )
        return result

    async def get_profile(self, profile_id: str, *, org_id: str) -> dict[str, Any]:
        result: dict[str, Any] = await self._request(
            "GET", f"/profiles/{_seg(profile_id)}", org_id=org_id
        )
        return result

    async def create_approval(
        self, payload: dict[str, Any], *, org_id: str, key: str
    ) -> dict[str, Any]:
        result: dict[str, Any] = await self._request(
            "POST", "/approvals", json=payload, org_id=org_id, idempotency_key=key
        )
        return result

    async def list_approvals(
        self, *, org_id: str, token: str, status: str | None = None
    ) -> list[dict[str, Any]]:
        body = await self._request(
            "GET",
            "/approvals",
            params={"status": status, "product": "ahanroba"},
            org_id=org_id,
            token=token,
        )
        return list(body.get("items", []))

    async def decide_approval(
        self, approval_id: str, decision: str, note: str | None, *, org_id: str, token: str
    ) -> dict[str, Any]:
        result: dict[str, Any] = await self._request(
            "POST",
            f"/approvals/{_seg(approval_id)}/decision",
            json={"decision": decision, "note": note},
            org_id=org_id,
            token=token,
        )
        return result

    async def agent_ledger(self, entries: Sequence[dict[str, Any]], *, org_id: str) -> None:
        await self._request(
            "POST", "/agents/ledger", json={"entries": list(entries)}, org_id=org_id
        )

    async def start_agent_run(
        self, payload: dict[str, Any], *, org_id: str, key: str | None = None
    ) -> dict[str, Any]:
        result: dict[str, Any] = await self._request(
            "POST", "/agents/runs", json=payload, org_id=org_id, idempotency_key=key
        )
        return result

    async def update_agent_run(
        self, run_id: str, payload: dict[str, Any], *, org_id: str
    ) -> dict[str, Any]:
        """Report a run's state (``running``, ``awaiting_approval``, ``succeeded`` ...)."""
        result: dict[str, Any] = await self._request(
            "PATCH", f"/agents/runs/{_seg(run_id)}", json=payload, org_id=org_id
        )
        return result
