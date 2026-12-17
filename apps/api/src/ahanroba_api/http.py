import json
from collections.abc import AsyncIterator, Callable, Coroutine
from contextlib import AsyncExitStack, asynccontextmanager
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any

import structlog
from fastapi import Header, Request, Response
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute
from sqlalchemy import delete, select, text, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from ahanroba_api.container import Services
from ahanroba_api.models import IdempotencyRecord
from ahanroba_common.crypto import body_hash
from ahanroba_common.errors import Problem

log = structlog.get_logger()
IN_PROGRESS_GRACE = timedelta(seconds=60)

IfMatch = Annotated[
    str,
    Header(
        alias="If-Match",
        pattern=r'^(\*|(W/)?"[0-9]+")$',
        description="ETag of the version being changed, as returned in the ETag header",
    ),
]
IdempotencyKey = Annotated[
    str,
    Header(
        alias="Idempotency-Key",
        min_length=8,
        max_length=200,
        pattern=r"^[!-~]+$",
        description="Unique key per logical write; a retry with the same key replays the result",
    ),
]


class IdempotentReplay(Exception):
    def __init__(self, status: int, body: Any) -> None:
        super().__init__("replay")
        self.status = status
        self.body = body


def etag_for(version: int) -> str:
    return f'"{version}"'


def check_if_match(if_match: str, version: int) -> None:
    if if_match.strip() not in {etag_for(version), f"W/{etag_for(version)}", "*"}:
        raise Problem(412, "version-conflict", current_version=version)


@dataclass(frozen=True, slots=True)
class _Claim:
    record_id: int
    services: Services
    session: AsyncSession
    tenant_id: str | None
    authority: str
    personal: bool


async def redact_receipts(session: AsyncSession, tenant_id: str) -> None:
    """Tombstone personal results without permitting their business writes again."""
    await session.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:name, 1))"),
        {"name": f"ahanroba:http:{tenant_id}"},
    )
    receipts = IdempotencyRecord.response
    marker = body_hash(tenant_id.encode())
    await session.execute(
        update(IdempotencyRecord)
        .where(
            receipts["organization"].astext == marker,
            receipts["personal"].astext == "true",
        )
        .values(response={"redacted": True})
    )


async def receipt_session(request: Request, services: Services) -> AsyncSession:
    """Keep the handler transaction open until the response is serialized."""
    stack: AsyncExitStack = request.state.receipt_stack
    session = await stack.enter_async_context(services.sessionmaker())
    await stack.enter_async_context(session.begin())
    return session


@asynccontextmanager
async def _reservation(
    services: Services, holder: AsyncSession | None, scope: str, key: str
) -> AsyncIterator[AsyncSession]:
    if holder is None:
        async with services.sessionmaker() as session, session.begin():
            yield session
        return
    # The tenant transaction may already be holding the last pool connection.
    # A transaction lock excludes a concurrent writer until its receipt commits.
    acquired = await holder.scalar(
        text("SELECT pg_try_advisory_xact_lock(hashtextextended(:name, 0))"),
        {"name": f"ahanroba:http:{scope}:{key}"},
    )
    if not acquired:
        raise Problem(409, "idempotency-in-progress")
    yield holder


async def idempotency_guard(
    request: Request,
    services: Services,
    scope: str,
    key: str,
    *,
    holder: AsyncSession | None = None,
    tenant_id: str | None = None,
    authority: str = "",
) -> None:
    # Paths carry caller-chosen ids of any length; the stored scope is a fixed-size hash.
    scope = body_hash(scope.encode())
    query = request.scope.get("query_string")
    body = await request.body()
    digest = body_hash(query + b"\0" + body if query else body)
    personal = not request.url.path.startswith("/v1/webhooks")
    if tenant_id and personal:
        if holder is None:
            raise RuntimeError("A tenant receipt needs a shared business transaction")
        # A reversal may purge imported people in the same transaction.
        undo = request.url.path.endswith("/revert")
        await holder.execute(
            text("SELECT pg_advisory_xact_lock(hashtextextended(:name, 1))")
            if undo
            else text("SELECT pg_advisory_xact_lock_shared(hashtextextended(:name, 1))"),
            {"name": f"ahanroba:http:{tenant_id}"},
        )
    async with _reservation(services, holder, scope, key) as session:
        existing = await session.scalar(
            select(IdempotencyRecord).where(
                IdempotencyRecord.scope == scope, IdempotencyRecord.key == key
            )
        )
        if existing is not None:
            if existing.request_hash != digest:
                raise Problem(422, "idempotency-key-reused")
            if existing.status_code is not None:
                result = existing.response
                if tenant_id is not None:
                    # A response stored by an older build cannot prove that it is
                    # still visible to this actor. Keep its key closed until expiry.
                    if not isinstance(result, dict) or not result.get("sealed"):
                        raise Problem(409, "receipt-redacted", refresh_required=True)
                    if result.get("authority") != authority:
                        raise Problem(403, "forbidden")
                    raw = services.cipher.decrypt(tenant_id, result["sealed"])
                    result = json.loads(raw)
                raise IdempotentReplay(existing.status_code, result)
            if datetime.now(UTC) - existing.created_at < IN_PROGRESS_GRACE:
                raise Problem(409, "idempotency-in-progress")
            # A long-running request may still own the row. Reclaim an
            # abandoned reservation only if its transaction released the lock.
            abandoned = await session.scalar(
                select(IdempotencyRecord)
                .where(IdempotencyRecord.id == existing.id, IdempotencyRecord.status_code.is_(None))
                .with_for_update(skip_locked=True)
            )
            if abandoned is None:
                raise Problem(409, "idempotency-in-progress")
            await session.delete(abandoned)
            await session.flush()
        record = IdempotencyRecord(scope=scope, key=key, request_hash=digest)
        session.add(record)
        try:
            await session.flush()
        except IntegrityError as exc:
            raise Problem(409, "idempotency-in-progress") from exc
        record_id = record.id
    # A public handler has a separate reservation and needs to claim its row.
    owner = holder if holder is not None else await receipt_session(request, services)
    request.state.idempotency = _Claim(record_id, services, owner, tenant_id, authority, personal)
    if holder is not None:
        return
    owned = await owner.scalar(
        select(IdempotencyRecord.id)
        .where(IdempotencyRecord.id == record_id, IdempotencyRecord.status_code.is_(None))
        .with_for_update(skip_locked=True)
    )
    if owned is None:
        raise Problem(409, "idempotency-in-progress")


class AhanrobaRoute(APIRoute):
    def get_route_handler(self) -> Callable[[Request], Coroutine[Any, Any, Response]]:
        original = super().get_route_handler()

        async def handler(request: Request) -> Response:
            try:
                async with AsyncExitStack() as stack:
                    request.state.receipt_stack = stack
                    response = await original(request)
                    claim: _Claim | None = getattr(request.state, "idempotency", None)
                    if claim is not None:
                        if response.status_code < 400:
                            await _save(claim, response)
                        else:
                            await claim.session.rollback()
            except IdempotentReplay as replay:
                return JSONResponse(
                    replay.body, status_code=replay.status, headers={"Idempotent-Replayed": "true"}
                )
            except BaseException:
                await _release(request)
                raise
            if response.status_code >= 400:
                await _release(request)
            return response

        return handler


async def _save(claim: _Claim, response: Response) -> None:
    raw = bytes(response.body) if hasattr(response, "body") else b""
    try:
        body = json.loads(raw) if raw else None
    except ValueError:
        body = None
    if claim.tenant_id is not None:
        body = {
            "organization": body_hash(claim.tenant_id.encode()),
            "authority": claim.authority,
            "personal": claim.personal,
            "sealed": claim.services.cipher.encrypt(
                claim.tenant_id, json.dumps(body, ensure_ascii=False)
            ),
        }
    saved = await claim.session.scalar(
        update(IdempotencyRecord)
        .where(IdempotencyRecord.id == claim.record_id, IdempotencyRecord.status_code.is_(None))
        .values(status_code=response.status_code, response=body)
        .returning(IdempotencyRecord.id)
    )
    if saved is None:
        raise RuntimeError("missing request reservation")


async def _release(request: Request) -> None:
    claim: _Claim | None = getattr(request.state, "idempotency", None)
    if claim is None or claim.tenant_id is not None:
        return
    # A commit may have succeeded even if its acknowledgement never arrived.
    # Only an unfinished reservation can be released by an error handler.
    try:
        async with claim.services.sessionmaker() as session, session.begin():
            await session.execute(
                delete(IdempotencyRecord).where(
                    IdempotencyRecord.id == claim.record_id, IdempotencyRecord.status_code.is_(None)
                )
            )
    except Exception:
        log.exception("idempotency_release_failed")
