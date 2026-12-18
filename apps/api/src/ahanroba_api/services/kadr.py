"""Hand people from a talent pool to Kadr's hiring pipeline through the shared Resana Core.

In the Resana Hire Stack Ahanroba keeps its own Core edition for sign-in and data, and talks to
Kadr as a partner product: the shared Core issues it a short-lived token that carries one scope,
``kadr.transfers:write``, and the organisation link (``kadr_org_id`` in the org settings) names
the Kadr company the people go to. Kadr de-duplicates, so sending the same person twice is safe.

Where each person stands comes back the same way: Ahanroba asks Kadr about the applications it sent,
every hour and right after a hand-off. Kadr answers with a status and the job title, never with
notes, scores or a rejection reason. A Kadr that is down changes nothing here; the next run retries.
"""

import re
import time
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Literal

import httpx
import structlog
from pydantic import AwareDatetime, BaseModel, Field, ValidationError
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from ahanroba_api.context import Ctx
from ahanroba_api.domain import texts
from ahanroba_api.domain.enums import PoolStage, TimelineKind
from ahanroba_api.domain.org_settings import OrgSettings
from ahanroba_api.domain.records import RetentionPolicy
from ahanroba_api.domain.roles import Action
from ahanroba_api.models import ContactPoint, TalentRecord
from ahanroba_api.schemas.work import KadrJobList, KadrTransferOut
from ahanroba_api.services import stages as stages_svc
from ahanroba_api.services import talent as talent_svc
from ahanroba_api.services.core import add_timeline, audit, now
from ahanroba_api.settings import Settings
from ahanroba_common.errors import Problem

log = structlog.get_logger()

SCOPE = "kadr.transfers:write"
STATUS_BATCH = 100
STATUS_RUN = 1000
CLOSED = frozenset({"rejected", "withdrawn"})
FINAL = CLOSED | {"hired"}
# A closed application can be reopened in Kadr, so recent ones are still asked about.
FINAL_RECHECK = timedelta(days=90)
_tokens: dict[tuple[str, str], tuple[str, float]] = {}


class KadrStanding(BaseModel):
    application_id: str = Field(max_length=64)
    job_title: str | None = Field(default=None, max_length=200)
    status: Literal["new", "reviewing", "interview", "offer", "hired", "rejected", "withdrawn"]
    changed_at: AwareDatetime


@dataclass(frozen=True)
class KadrLink:
    api_url: str
    token_url: str
    client_id: str
    client_secret: str
    org_id: str


def link(settings: Settings, org: OrgSettings, tenant_id: str | None = None) -> KadrLink:
    """The company people are handed to. On one shared Core it is always the caller's own."""
    company = tenant_id if settings.one_core else org.kadr_org_id
    if not (
        org.kadr_enabled
        and company
        and settings.kadr_api_url
        and settings.ecosystem_token_url
        and settings.ecosystem_client_secret.get_secret_value()
    ):
        raise Problem(
            409,
            "kadr-not-connected",
            detail="Connect Kadr in settings (and the Resana Hire Stack) to hand people off",
            manual_handoff=org.kadr_enabled,
        )
    return KadrLink(
        api_url=settings.kadr_api_url.rstrip("/"),
        token_url=settings.ecosystem_token_url,
        client_id=settings.ecosystem_client_id,
        client_secret=settings.ecosystem_client_secret.get_secret_value(),
        org_id=company,
    )


class KadrClient:
    def __init__(self, target: KadrLink, http: httpx.AsyncClient | None = None) -> None:
        self.target = target
        self._http = http

    async def _token(self, http: httpx.AsyncClient) -> str:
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
            raise Problem(502, "kadr-unavailable", detail="The shared Core did not answer") from exc
        if res.status_code != 200:
            raise Problem(
                502, "kadr-unavailable", detail="The shared Core refused Ahanroba's credentials"
            )
        body = res.json()
        token = str(body["access_token"])
        _tokens[key] = (token, time.monotonic() + max(int(body.get("expires_in", 300)) - 60, 30))
        return token

    async def _request(self, method: str, path: str, **kwargs: Any) -> httpx.Response:
        async with (
            httpx.AsyncClient(timeout=15) if self._http is None else _Borrowed(self._http)
        ) as http:
            headers = {
                "Authorization": f"Bearer {await self._token(http)}",
                "X-Resana-Org": self.target.org_id,
                **kwargs.pop("headers", {}),
            }
            try:
                res = await http.request(
                    method, f"{self.target.api_url}{path}", headers=headers, **kwargs
                )
            except httpx.HTTPError as exc:
                raise Problem(502, "kadr-unavailable", detail="Kadr did not answer") from exc
        if res.status_code in (401, 403):
            _tokens.pop((self.target.token_url, self.target.client_id), None)
            raise Problem(502, "kadr-unavailable", detail="Kadr refused the partner token")
        if res.status_code == 400 and path == "/v1/transfers/jobs":
            raise Problem(422, "validation-error", detail="Invalid job list cursor")
        if res.status_code == 404:
            raise Problem(404, "kadr-job-not-found")
        if res.status_code == 409:
            try:
                body = res.json()
            except ValueError:
                body = {}
            if isinstance(body, dict) and body.get("code") == "KADR_CONTACT_CONFLICT":
                raise Problem(409, "kadr-contact-conflict")
            raise Problem(409, "kadr-job-closed")
        if res.status_code == 422:
            raise Problem(422, "validation-error", detail=res.json().get("detail"))
        if res.status_code >= 400:
            raise Problem(502, "kadr-unavailable", detail=f"Kadr answered {res.status_code}")
        return res

    async def job_page(
        self, *, q: str | None = None, limit: int = 100, cursor: str | None = None
    ) -> KadrJobList:
        params = {"limit": str(limit)}
        if q and q.strip():
            params["q"] = q.strip()
        if cursor:
            params["cursor"] = cursor
        res = await self._request("GET", "/v1/transfers/jobs", params=params)
        try:
            page = KadrJobList.model_validate(res.json())
        except (ValidationError, ValueError) as exc:
            raise Problem(502, "kadr-unavailable", detail="Kadr's answer was not readable") from exc
        if (
            len(page.items) > limit
            or len({row.id for row in page.items}) != len(page.items)
            or (page.next_cursor and (not page.items or page.next_cursor == cursor))
        ):
            raise Problem(502, "kadr-unavailable", detail="Kadr did not return a valid page")
        return page

    async def open_jobs(self) -> list[dict[str, Any]]:
        return [job.model_dump() for job in (await self.job_page()).items]

    async def transfer(
        self, *, job_id: str, candidate: dict[str, Any], ref: str, consent_basis: str | None
    ) -> dict[str, Any]:
        res = await self._request(
            "POST",
            "/v1/transfers",
            json={
                "job_id": job_id,
                "candidate": candidate,
                "source": {"product": "ahanroba", "ref": ref},
                "consent_basis": consent_basis,
            },
        )
        try:
            receipt = KadrTransferOut.model_validate(res.json(), strict=True)
        except (ValueError, ValidationError) as exc:
            raise Problem(502, "kadr-unavailable", detail="Kadr sent an invalid receipt") from exc
        ref_id = receipt.application_id
        if (
            receipt.job_id != job_id
            or re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}", ref_id) is None
        ):
            raise Problem(502, "kadr-unavailable", detail="Kadr sent an invalid receipt")
        return receipt.model_dump(exclude_none=True)

    async def standings(self, application_ids: Sequence[str]) -> dict[str, KadrStanding]:
        res = await self._request(
            "GET", "/v1/transfers/status", params={"application_id": list(application_ids)}
        )
        try:
            rows = [KadrStanding.model_validate(item) for item in res.json()["items"]]
        except (ValidationError, ValueError, KeyError, TypeError) as exc:
            raise Problem(502, "kadr-unavailable", detail="Kadr's answer was not readable") from exc
        return {row.application_id: row for row in rows}


class _Borrowed:
    """An injected client (tests, or a shared one) that the request must not close."""

    def __init__(self, http: httpx.AsyncClient) -> None:
        self.http = http

    async def __aenter__(self) -> httpx.AsyncClient:
        return self.http

    async def __aexit__(self, *exc: object) -> None:
        return None


def _transfer_identity(
    name_fa: str | None, name_en: str | None, location: str | None
) -> tuple[str, str | None]:
    """Check Kadr's narrower name and city limits before decrypting contact details."""
    names = ((value or "").strip() for value in (name_fa, name_en))
    name = next((value for value in names if 2 <= len(value) <= 200), None)
    if name is None:
        raise Problem(
            422, "validation-error", detail="Kadr needs a name of at least two characters"
        )
    city = (location or "").strip() or None
    if city and len(city) > 80:
        raise Problem(
            422, "validation-error", detail="Kadr accepts a city of at most 80 characters"
        )
    return name, city


async def candidate_of(ctx: Ctx, talent_id: str) -> dict[str, Any]:
    record = await talent_svc.load(ctx, talent_id)
    name, city = _transfer_identity(record.name_fa, record.name_en, record.location)
    points = (
        await ctx.session.scalars(select(ContactPoint).where(ContactPoint.talent_id == talent_id))
    ).all()
    usable = sorted((p for p in points if not p.bounced), key=lambda p: not p.verified)

    def first(kind: str) -> str | None:
        for point in usable:
            if point.type == kind:
                return ctx.services.cipher.decrypt(ctx.org_id, point.value_encrypted)
        return None

    email, phone = first("email"), first("phone")
    if not (email or phone):
        raise Problem(422, "validation-error", detail="Kadr needs a phone number or an email")
    return {
        "name": name,
        "email": email,
        "phone": phone,
        "city": city,
        "headline": record.headline,
        "links": list(record.links or [])[:10],
    }


async def transfer(
    ctx: Ctx, org: OrgSettings, talent_id: str, job_id: str, http: httpx.AsyncClient | None = None
) -> dict[str, Any]:
    ctx.require(Action.SEND_TO_KADR)
    client = KadrClient(link(ctx.services.settings, org, ctx.org_id), http)
    record = await talent_svc.load(ctx, talent_id, for_update=True)
    result = await client.transfer(
        job_id=job_id,
        candidate=await candidate_of(ctx, talent_id),
        ref=talent_id,
        consent_basis=record.primary_basis,
    )
    changed = record.kadr_candidate_ref != result["application_id"]
    if changed:
        record.kadr_candidate_ref = result["application_id"]
        record.kadr_status = record.kadr_job_title = None
        record.kadr_status_at = record.kadr_checked_at = None
    audit(
        ctx.session,
        ctx.org_id,
        ctx.user_id,
        "kadr.transferred",
        talent_id,
        job_id=job_id,
        application_id=result["application_id"],
        duplicate=bool(result.get("duplicate")),
    )
    if changed:
        await stages_svc.on_handed_off(ctx.session, ctx.org_id, talent_id, ctx.user_id)
    await ctx.session.flush()
    try:
        await refresh(ctx.session, ctx.org_id, org, client, [record])
    except Problem as exc:
        log.warning("kadr_status_deferred", talent_id=talent_id, reason=exc.detail)
    return result


async def _apply(
    session: AsyncSession,
    tenant_id: str,
    org: OrgSettings,
    record: TalentRecord,
    standing: KadrStanding,
) -> bool:
    record.kadr_job_title = standing.job_title
    if record.kadr_status == standing.status:
        return False
    previous = record.kadr_status
    record.kadr_status = standing.status
    record.kadr_status_at = standing.changed_at
    status = texts.text(f"kadr.status.{standing.status}", org.locale)
    await add_timeline(
        session,
        tenant_id,
        record.id,
        TimelineKind.KADR_STAGE,
        summary=f"{standing.job_title}: {status}" if standing.job_title else status,
        ref=standing.application_id,
        meta={"from": previous, "to": standing.status},
        retention=RetentionPolicy(org.retention_months, org.re_permission_lead_days),
    )
    if standing.status in CLOSED and org.kadr_closed_stage != "keep":
        await stages_svc.on_kadr_closed(
            session, tenant_id, record.id, PoolStage(org.kadr_closed_stage)
        )
    return True


async def refresh(
    session: AsyncSession,
    tenant_id: str,
    org: OrgSettings,
    client: KadrClient,
    records: Sequence[TalentRecord],
) -> int:
    """Ask Kadr where these people stand and record what changed."""
    changed = 0
    for start in range(0, len(records), STATUS_BATCH):
        batch = records[start : start + STATUS_BATCH]
        standings = await client.standings([str(r.kadr_candidate_ref) for r in batch])
        for record in batch:
            record.kadr_checked_at = now()
            standing = standings.get(str(record.kadr_candidate_ref))
            if standing and await _apply(session, tenant_id, org, record, standing):
                changed += 1
        await session.flush()
    return changed


async def due(session: AsyncSession, at: datetime) -> Sequence[TalentRecord]:
    return (
        await session.scalars(
            select(TalentRecord)
            .where(
                TalentRecord.kadr_candidate_ref.is_not(None),
                TalentRecord.merged_into.is_(None),
                or_(
                    TalentRecord.kadr_status.is_(None),
                    TalentRecord.kadr_status.not_in(FINAL),
                    TalentRecord.kadr_status_at > at - FINAL_RECHECK,
                ),
            )
            .order_by(TalentRecord.kadr_checked_at.asc().nulls_first(), TalentRecord.id)
            .limit(STATUS_RUN)
            .with_for_update(skip_locked=True, key_share=True)
        )
    ).all()


async def check_now(
    ctx: Ctx, org: OrgSettings, talent_id: str, http: httpx.AsyncClient | None = None
) -> TalentRecord:
    ctx.require(Action.SEND_TO_KADR)
    record = await talent_svc.load(ctx, talent_id)
    if record.kadr_candidate_ref is None:
        raise Problem(409, "invalid-state", detail="This person was not sent to Kadr")
    client = KadrClient(link(ctx.services.settings, org, ctx.org_id), http)
    await refresh(ctx.session, ctx.org_id, org, client, [record])
    return record


async def open_jobs(
    ctx: Ctx,
    org: OrgSettings,
    http: httpx.AsyncClient | None = None,
    *,
    q: str | None = None,
    limit: int = 100,
    cursor: str | None = None,
) -> KadrJobList:
    ctx.require(Action.SEND_TO_KADR)
    client = KadrClient(link(ctx.services.settings, org, ctx.org_id), http)
    return await client.job_page(q=q, limit=limit, cursor=cursor)
