import asyncio
import socket
import time
from dataclasses import dataclass
from datetime import timedelta
from ipaddress import ip_address
from urllib.parse import urlsplit, urlunsplit

import httpx
import structlog
from sqlalchemy import func, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from ahanroba_api.container import Services
from ahanroba_api.context import Ctx
from ahanroba_api.db import set_tenant, tenant_session
from ahanroba_api.domain import webhooks as wh
from ahanroba_api.http import check_if_match
from ahanroba_api.models import WebhookDelivery, WebhookEndpoint
from ahanroba_api.schemas.webhooks import (
    WebhookCreated,
    WebhookDeliveryOut,
    WebhookIn,
    WebhookOut,
    WebhookPatch,
    WebhookSecretOut,
)
from ahanroba_api.services.core import admin_ids, audit, notify, now
from ahanroba_common.errors import Problem
from ahanroba_common.events import PUBLIC_EVENTS, SOURCE_API, CloudEvent, make_event
from ahanroba_common.ids import new_id
from ahanroba_common.metrics import WEBHOOK_BACKLOG, WEBHOOK_DELIVERIES
from ahanroba_common.pagination import Page, decode_cursor, encode_cursor

log = structlog.get_logger()
LEASE = timedelta(minutes=2)
TIMEOUT_S = 10.0
CONCURRENCY = 8


def _secrets(services: Services, e: WebhookEndpoint) -> list[str]:
    current = [services.cipher.decrypt(e.tenant_id, e.secret)]
    if e.previous_secret and e.previous_secret_expires_at and e.previous_secret_expires_at > now():
        current.append(services.cipher.decrypt(e.tenant_id, e.previous_secret))
    return current


def _out(services: Services, e: WebhookEndpoint) -> WebhookOut:
    secret = services.cipher.decrypt(e.tenant_id, e.secret)
    expires = e.previous_secret_expires_at
    return WebhookOut(
        id=e.id,
        url=e.url,
        description=e.description,
        event_types=list(e.event_types),
        enabled=e.enabled,
        disabled_reason=e.disabled_reason,
        failing_since=e.failing_since,
        secret_hint="…" + secret[-4:],
        previous_secret_expires_at=expires if expires and expires > now() else None,
        created_by=e.created_by,
        created_at=e.created_at,
        version=e.version,
    )


def _delivery_out(d: WebhookDelivery) -> WebhookDeliveryOut:
    return WebhookDeliveryOut(
        id=d.id,
        event_id=d.event_id,
        event_type=d.event_type,
        status=d.status,
        attempts=d.attempts,
        next_attempt_at=d.next_attempt_at if d.status == "pending" else None,
        last_attempt_at=d.last_attempt_at,
        last_status_code=d.last_status_code,
        last_error=d.last_error,
        last_duration_ms=d.last_duration_ms,
        created_at=d.created_at,
        delivered_at=d.delivered_at,
    )


def _check_url(ctx: Ctx, url: str) -> None:
    problem = wh.url_problem(
        url, allow_private=ctx.services.settings.webhooks_allow_private_targets
    )
    if problem:
        raise Problem(422, "webhook-url-rejected", detail=problem)


async def _get(ctx: Ctx, webhook_id: str) -> WebhookEndpoint:
    e = await ctx.session.get(WebhookEndpoint, webhook_id)
    if e is None:
        raise Problem(404, "not-found")
    return e


async def list_endpoints(ctx: Ctx) -> list[WebhookOut]:
    rows = await ctx.session.scalars(select(WebhookEndpoint).order_by(WebhookEndpoint.created_at))
    return [_out(ctx.services, e) for e in rows.all()]


async def get(ctx: Ctx, webhook_id: str) -> WebhookOut:
    return _out(ctx.services, await _get(ctx, webhook_id))


async def create(ctx: Ctx, body: WebhookIn) -> WebhookCreated:
    count = await ctx.session.scalar(select(func.count()).select_from(WebhookEndpoint))
    if (count or 0) >= wh.MAX_ENDPOINTS:
        raise Problem(409, "webhook-limit", detail=f"at most {wh.MAX_ENDPOINTS} endpoints")
    _check_url(ctx, body.url)
    secret = wh.new_secret()
    e = WebhookEndpoint(
        id=new_id("whk"),
        tenant_id=ctx.org_id,
        url=body.url,
        description=body.description,
        event_types=sorted(set(body.event_types)),
        secret=ctx.services.cipher.encrypt(ctx.org_id, secret),
        enabled=True,
        created_by=ctx.user_id,
    )
    ctx.session.add(e)
    await ctx.session.flush()
    await ctx.session.refresh(e)
    audit(ctx.session, ctx.org_id, ctx.user_id, "webhook.created", e.id, events=e.event_types)
    return WebhookCreated(**_out(ctx.services, e).model_dump(), secret=secret)


async def update_endpoint(
    ctx: Ctx, webhook_id: str, body: WebhookPatch, if_match: str
) -> WebhookOut:
    e = await _get(ctx, webhook_id)
    check_if_match(if_match, e.version)
    changes = body.model_dump(exclude_unset=True)
    if "url" in changes:
        _check_url(ctx, changes["url"])
        e.url = changes["url"]
    if "description" in changes:
        e.description = changes["description"]
    if "event_types" in changes:
        e.event_types = sorted(set(changes["event_types"]))
    if "enabled" in changes:
        e.enabled = bool(changes["enabled"])
        e.disabled_reason = None if e.enabled else "manual"
        e.failing_since = None
    e.bump()
    await ctx.session.flush()
    await ctx.session.refresh(e)
    audit(ctx.session, ctx.org_id, ctx.user_id, "webhook.updated", e.id, fields=sorted(changes))
    return _out(ctx.services, e)


async def remove(ctx: Ctx, webhook_id: str) -> None:
    e = await _get(ctx, webhook_id)
    await ctx.session.delete(e)
    audit(ctx.session, ctx.org_id, ctx.user_id, "webhook.deleted", webhook_id)


async def rotate_secret(ctx: Ctx, webhook_id: str) -> WebhookSecretOut:
    e = await _get(ctx, webhook_id)
    secret = wh.new_secret()
    e.previous_secret = e.secret
    e.previous_secret_expires_at = now() + wh.PREVIOUS_SECRET_GRACE
    e.secret = ctx.services.cipher.encrypt(ctx.org_id, secret)
    e.bump()
    audit(ctx.session, ctx.org_id, ctx.user_id, "webhook.secret_rotated", e.id)
    return WebhookSecretOut(secret=secret, previous_secret_expires_at=e.previous_secret_expires_at)


def _delivery(e: WebhookEndpoint, event: CloudEvent) -> WebhookDelivery:
    return WebhookDelivery(
        id=new_id("whd"),
        tenant_id=e.tenant_id,
        endpoint_id=e.id,
        event_id=event.id,
        event_type=event.type,
        payload=event.to_bytes(),
        status="pending",
        attempts=0,
        next_attempt_at=now(),
    )


async def send_test(ctx: Ctx, webhook_id: str) -> WebhookDeliveryOut:
    e = await _get(ctx, webhook_id)
    event = make_event(
        wh.TEST_EVENT,
        {"webhook_id": e.id, "tenant_id": ctx.org_id, "requested_by": ctx.user_id},
        source=SOURCE_API,
        subject=e.id,
        tenant_id=ctx.org_id,
    )
    d = _delivery(e, event)
    ctx.session.add(d)
    await ctx.session.flush()
    await ctx.session.refresh(d)
    return _delivery_out(d)


async def deliveries(
    ctx: Ctx, webhook_id: str, status: str | None, limit: int, cursor: str | None
) -> Page[WebhookDeliveryOut]:
    await _get(ctx, webhook_id)
    stmt = select(WebhookDelivery).where(WebhookDelivery.endpoint_id == webhook_id)
    if status:
        stmt = stmt.where(WebhookDelivery.status == status)
    if cursor:
        stmt = stmt.where(WebhookDelivery.id < decode_cursor(cursor)[0])
    rows = (
        await ctx.session.scalars(stmt.order_by(WebhookDelivery.id.desc()).limit(limit + 1))
    ).all()
    return Page(
        items=[_delivery_out(d) for d in rows[:limit]],
        next_cursor=encode_cursor(rows[limit - 1].id) if len(rows) > limit else None,
    )


async def retry(ctx: Ctx, webhook_id: str, delivery_id: str) -> WebhookDeliveryOut:
    d = await ctx.session.get(WebhookDelivery, delivery_id, with_for_update=True)
    if d is None or d.endpoint_id != webhook_id:
        raise Problem(404, "not-found")
    if d.status == "pending":
        raise Problem(409, "webhook-delivery-pending")
    d.status = "pending"
    d.attempts = 0
    d.next_attempt_at = now()
    d.delivered_at = None
    audit(ctx.session, ctx.org_id, ctx.user_id, "webhook.redelivery", d.id)
    await ctx.session.flush()
    return _delivery_out(d)


async def fan_out(services: Services, event: CloudEvent) -> int:
    tenant = event.tenantid
    if not tenant or event.type not in PUBLIC_EVENTS:
        return 0
    async with tenant_session(services.sessionmaker, tenant) as session:
        endpoints = (
            await session.scalars(
                select(WebhookEndpoint).where(
                    WebhookEndpoint.enabled.is_(True),
                    WebhookEndpoint.event_types.contains([event.type]),
                )
            )
        ).all()
        if not endpoints:
            return 0
        body = event.to_bytes()
        current = now()
        await session.execute(
            insert(WebhookDelivery)
            .values(
                [
                    {
                        "id": new_id("whd"),
                        "tenant_id": tenant,
                        "endpoint_id": e.id,
                        "event_id": event.id,
                        "event_type": event.type,
                        "payload": body,
                        "status": "pending",
                        "attempts": 0,
                        "next_attempt_at": current,
                    }
                    for e in endpoints
                ]
            )
            .on_conflict_do_nothing(index_elements=["endpoint_id", "event_id"])
        )
    return len(endpoints)


@dataclass(frozen=True, slots=True)
class Outcome:
    status_code: int | None
    error: str | None
    duration_ms: int

    @property
    def ok(self) -> bool:
        return self.status_code is not None and 200 <= self.status_code < 300


async def _resolve(host: str, port: int) -> list[str]:
    infos = await asyncio.get_running_loop().getaddrinfo(host, port, type=socket.SOCK_STREAM)
    return list(dict.fromkeys(str(info[4][0]).split("%")[0] for info in infos))


async def send(
    client: httpx.AsyncClient,
    url: str,
    headers: dict[str, str],
    body: bytes,
    *,
    allow_private: bool,
) -> Outcome:
    started = time.perf_counter()

    def done(status: int | None, error: str | None) -> Outcome:
        return Outcome(status, error, int((time.perf_counter() - started) * 1000))

    parts = urlsplit(url)
    host = parts.hostname or ""
    port = parts.port or (443 if parts.scheme == "https" else 80)
    try:
        addresses = [ip_address(a) for a in await _resolve(host, port)]
    except OSError as exc:
        return done(None, f"dns: {exc}"[:300])
    if not addresses:
        return done(None, "dns: no address")
    if not allow_private and not all(wh.public_address(a) for a in addresses):
        return done(None, "blocked: the host resolves to a private address")
    target = min(addresses, key=lambda a: a.version)
    literal = f"[{target}]" if target.version == 6 else str(target)
    pinned = urlunsplit((parts.scheme, f"{literal}:{port}", parts.path or "/", parts.query, ""))
    try:
        async with client.stream(
            "POST",
            pinned,
            content=body,
            headers={**headers, "host": parts.netloc},
            extensions={"sni_hostname": host},
        ) as resp:
            status = resp.status_code
    except httpx.HTTPError as exc:
        return done(None, f"{type(exc).__name__}: {exc}"[:300])
    return done(status, None if 200 <= status < 300 else f"HTTP {status}")


async def _claim(services: Services, batch: int) -> list[str]:
    async with services.sessionmaker() as session, session.begin():
        await set_tenant(session, None)
        current = now()
        ids = (
            await session.scalars(
                select(WebhookDelivery.id)
                .join(WebhookEndpoint, WebhookEndpoint.id == WebhookDelivery.endpoint_id)
                .where(
                    WebhookDelivery.status == "pending",
                    WebhookDelivery.next_attempt_at <= current,
                    or_(
                        WebhookEndpoint.enabled.is_(True),
                        WebhookDelivery.event_type == wh.TEST_EVENT,
                    ),
                )
                .order_by(WebhookDelivery.next_attempt_at)
                .limit(batch)
                .with_for_update(of=WebhookDelivery, skip_locked=True)
            )
        ).all()
        if ids:
            await session.execute(
                update(WebhookDelivery)
                .where(WebhookDelivery.id.in_(ids))
                .values(next_attempt_at=current + LEASE)
            )
        oldest = await session.scalar(
            select(func.min(WebhookDelivery.next_attempt_at)).where(
                WebhookDelivery.status == "pending", WebhookDelivery.next_attempt_at <= current
            )
        )
        WEBHOOK_BACKLOG.set((current - oldest).total_seconds() if oldest else 0.0)
        return list(ids)


async def _attempt(services: Services, client: httpx.AsyncClient, delivery_id: str) -> None:
    async with tenant_session(services.sessionmaker, None) as session:
        d = await session.get(WebhookDelivery, delivery_id)
        e = await session.get(WebhookEndpoint, d.endpoint_id) if d else None
        if d is None or e is None or d.status != "pending":
            return
        url, body, msg_id = e.url, d.payload, d.event_id
        secrets = _secrets(services, e)
    timestamp = int(time.time())
    outcome = await send(
        client,
        url,
        wh.headers(msg_id, timestamp, body, secrets),
        body,
        allow_private=services.settings.webhooks_allow_private_targets,
    )
    async with tenant_session(services.sessionmaker, None) as session:
        d = await session.get(WebhookDelivery, delivery_id, with_for_update=True)
        e = await session.get(WebhookEndpoint, d.endpoint_id, with_for_update=True) if d else None
        if d is None or e is None:
            return
        await _record(services, session, d, e, outcome)


async def _record(
    services: Services, session: AsyncSession, d: WebhookDelivery, e: WebhookEndpoint, o: Outcome
) -> None:
    current = now()
    test = d.event_type == wh.TEST_EVENT
    d.attempts += 1
    d.last_attempt_at = current
    d.last_status_code = o.status_code
    d.last_error = o.error
    d.last_duration_ms = o.duration_ms
    if o.ok:
        d.status = "delivered"
        d.delivered_at = current
        d.next_attempt_at = None
        if not test:
            e.failing_since = None
        WEBHOOK_DELIVERIES.labels("delivered").inc()
        return
    delay = None if test else wh.next_delay(d.attempts)
    if o.status_code == 410 and not test:
        d.status, d.next_attempt_at = "failed", None
        await _disable(services, session, e, "gone")
        WEBHOOK_DELIVERIES.labels("gone").inc()
        return
    if delay is None:
        d.status, d.next_attempt_at = "failed", None
        WEBHOOK_DELIVERIES.labels("failed").inc()
    else:
        d.next_attempt_at = current + timedelta(seconds=delay)
        WEBHOOK_DELIVERIES.labels("retry").inc()
    if test:
        return
    e.failing_since = e.failing_since or current
    if e.enabled and current - e.failing_since >= wh.DISABLE_AFTER:
        await _disable(services, session, e, "failing")


async def _disable(
    services: Services, session: AsyncSession, e: WebhookEndpoint, reason: str
) -> None:
    if not e.enabled:
        return
    e.enabled = False
    e.disabled_reason = reason
    e.bump()
    host = urlsplit(e.url).hostname or e.url
    try:
        recipients = await admin_ids(services, e.tenant_id)
    except Exception:
        log.warning("webhook_admins_unavailable", endpoint_id=e.id)
        recipients = []
    notify(
        session,
        e.tenant_id,
        recipients or [e.created_by],
        "webhook_disabled",
        key=f"webhook_disabled_{reason}",
        params={"host": host},
        link="/settings/webhooks",
    )
    audit(session, e.tenant_id, None, "webhook.disabled", e.id, reason=reason)


async def deliver_once(services: Services, client: httpx.AsyncClient, batch: int = 50) -> int:
    ids = await _claim(services, batch)
    if not ids:
        return 0
    gate = asyncio.Semaphore(CONCURRENCY)

    async def one(delivery_id: str) -> None:
        async with gate:
            try:
                await _attempt(services, client, delivery_id)
            except Exception:
                log.exception("webhook_attempt_failed", delivery_id=delivery_id)

    await asyncio.gather(*(one(i) for i in ids))
    return len(ids)


async def deliver_forever(services: Services, stop: asyncio.Event, interval: float = 1.0) -> None:
    # Connections are pinned to checked addresses, so none is reused for another host.
    async with httpx.AsyncClient(
        timeout=TIMEOUT_S,
        follow_redirects=False,
        trust_env=False,
        limits=httpx.Limits(max_keepalive_connections=0),
    ) as client:
        while not stop.is_set():
            try:
                sent = await deliver_once(services, client)
            except Exception:
                log.exception("webhook_delivery_loop_failed")
                sent = 0
            if sent == 0:
                try:
                    await asyncio.wait_for(stop.wait(), timeout=interval)
                except TimeoutError:
                    continue
