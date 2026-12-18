from datetime import datetime, timedelta

from sqlalchemy import func, select

from ahanroba_api.context import Ctx
from ahanroba_api.db import one_at_a_time
from ahanroba_api.domain.enums import Channel, RequestStatus, TemplateKind
from ahanroba_api.domain.roles import Action
from ahanroba_api.domain.templates import lint
from ahanroba_api.models import NetworkContactRequest, NetworkView, TalentRecord
from ahanroba_api.schemas.work import ContactRequestIn, ContactRequestOut, NetworkProfileOut
from ahanroba_api.services.core import (
    audit,
    entitlement,
    notify,
    now,
    owner_ids,
    require_outreach_allowed,
    require_record_capacity,
)
from ahanroba_common.errors import Problem
from ahanroba_common.ids import new_id
from ahanroba_common.pagination import Page, decode_time_cursor, encode_cursor
from ahanroba_common.platform import CoreError, CoreUnavailable
from ahanroba_common.ratelimit import Limit, enforce, hit

FREE_REVIEW = timedelta(days=30)
REQUEST_TTL = timedelta(days=14)
DECLINE_COOLDOWN = timedelta(days=90)
HOURLY_VIEWS = Limit("network_views_hour", 100, 3600)
VIEW_ALERT = Limit("network_views_alert", 200, 3600)


def _month_start() -> datetime:
    current = now()
    return current.replace(day=1, hour=0, minute=0, second=0, microsecond=0)


async def views_remaining(ctx: Ctx) -> tuple[int, int]:
    quota = await entitlement(ctx.services, ctx.org_id, "ahanroba:network_views_per_month")
    used = await ctx.session.scalar(
        select(func.count())
        .select_from(NetworkView)
        .where(
            NetworkView.tenant_id == ctx.org_id,
            NetworkView.charged.is_(True),
            NetworkView.viewed_at >= _month_start(),
        )
    )
    return quota, max(quota - int(used or 0), 0)


async def _request_status(ctx: Ctx, profile_id: str) -> str | None:
    row = await ctx.session.scalar(
        select(NetworkContactRequest.status)
        .where(NetworkContactRequest.resana_profile_id == profile_id)
        .order_by(NetworkContactRequest.created_at.desc())
        .limit(1)
    )
    return row


async def view_profile(ctx: Ctx, profile_id: str) -> NetworkProfileOut:
    ctx.require(Action.NETWORK)
    await one_at_a_time(ctx.session, f"ahanroba-network-views:{ctx.org_id}")
    recent = await ctx.session.scalar(
        select(func.count())
        .select_from(NetworkView)
        .where(
            NetworkView.user_id == ctx.user_id,
            NetworkView.resana_profile_id == profile_id,
            NetworkView.viewed_at > now() - FREE_REVIEW,
        )
    )
    charged = not recent
    _, remaining = await views_remaining(ctx)
    if charged:
        if remaining <= 0:
            raise Problem(
                402,
                "network-quota-exhausted",
                detail="Monthly network profile views are used up for this workspace",
            )
        await enforce(ctx.services.redis, HOURLY_VIEWS, f"{ctx.org_id}:{ctx.user_id}")
    try:
        profile = await ctx.services.platform.get_profile(profile_id, org_id=ctx.org_id)
    except CoreError as exc:
        if exc.status == 404:
            raise Problem(
                404, "not-found", detail="This profile is no longer discoverable"
            ) from exc
        raise Problem(503, "core-unavailable") from exc
    except CoreUnavailable as exc:
        raise Problem(503, "core-unavailable") from exc
    ctx.session.add(
        NetworkView(
            tenant_id=ctx.org_id, user_id=ctx.user_id, resana_profile_id=profile_id, charged=charged
        )
    )
    audit(
        ctx.session, ctx.org_id, ctx.user_id, "network.profile_viewed", profile_id, charged=charged
    )
    alert = await hit(ctx.services.redis, VIEW_ALERT, f"{ctx.org_id}:{ctx.user_id}")
    if alert.remaining == -1:
        notify(
            ctx.session,
            ctx.org_id,
            await owner_ids(ctx.services, ctx.org_id),
            "view_anomaly",
            key="network_view_anomaly",
            params={"user": ctx.user_id},
        )
    visible = profile.get("visible_fields", [])
    return NetworkProfileOut(
        network_ref=f"network:{profile_id}",
        profile_id=profile_id,
        headline=profile.get("headline") if "headline" in visible else None,
        city=profile.get("city") if "city" in visible else None,
        remote_ok=profile.get("remote_ok"),
        experience_years=profile.get("experience_years") if "experience_years" in visible else None,
        skills=profile.get("skills", []) if "skills" in visible else [],
        industries=profile.get("industries", []) if "industries" in visible else [],
        summary=profile.get("summary") if "summary" in visible else None,
        visible_fields=visible,
        charged=charged,
        views_remaining=remaining - (1 if charged else 0),
        request_status=await _request_status(ctx, profile_id),
    )


async def request_contact(ctx: Ctx, body: ContactRequestIn) -> ContactRequestOut:
    ctx.require(Action.NETWORK)
    ctx.services.settings.require_sender()
    await require_outreach_allowed(ctx.session, ctx.org_id)
    report = lint(body.message, channel=Channel.EMAIL, kind=TemplateKind.NETWORK_REQUEST)
    if not report.passed:
        raise Problem(422, "template-lint-failed", lint=report.as_dict())
    # one request to a person at a time, and one place of the workspace's month at a time
    await one_at_a_time(ctx.session, f"ahanroba-network-person:{ctx.org_id}:{body.profile_id}")
    await one_at_a_time(ctx.session, f"ahanroba-network-requests:{ctx.org_id}")
    open_or_recent = await ctx.session.scalar(
        select(NetworkContactRequest).where(
            NetworkContactRequest.resana_profile_id == body.profile_id,
            (NetworkContactRequest.status == RequestStatus.PENDING)
            | (
                (NetworkContactRequest.status == RequestStatus.DECLINED)
                & (NetworkContactRequest.decided_at > now() - DECLINE_COOLDOWN)
            ),
        )
    )
    if open_or_recent is not None:
        raise Problem(409, "duplicate-contact-request", existing_status=open_or_recent.status)
    quota = await entitlement(ctx.services, ctx.org_id, "ahanroba:network_requests_per_month")
    used = await ctx.session.scalar(
        select(func.count())
        .select_from(NetworkContactRequest)
        .where(
            NetworkContactRequest.tenant_id == ctx.org_id,
            NetworkContactRequest.created_at >= _month_start(),
        )
    )
    if int(used or 0) >= quota:
        raise Problem(
            402,
            "network-quota-exhausted",
            detail="Monthly contact requests are used up for this workspace",
        )
    existing = await ctx.session.scalar(
        select(TalentRecord.id).where(
            TalentRecord.tenant_id == ctx.org_id, TalentRecord.resana_profile_ref == body.profile_id
        )
    )
    if existing is None:
        await require_record_capacity(ctx.services, ctx.session, ctx.org_id)
    rid = new_id("ncr")
    try:
        sent = await ctx.services.platform.send_message(
            {
                "channel": "resana_chat",
                "to": {"profile_id": body.profile_id},
                "body": body.message,
                "kind": "contact_request",
                "ref": rid,
            },
            org_id=ctx.org_id,
            key=rid,
        )
    except CoreError as exc:
        if exc.status == 404:
            raise Problem(
                404, "not-found", detail="This profile is no longer discoverable"
            ) from exc
        raise Problem(503, "core-unavailable") from exc
    except CoreUnavailable as exc:
        raise Problem(503, "core-unavailable") from exc
    req = NetworkContactRequest(
        id=rid,
        tenant_id=ctx.org_id,
        resana_profile_id=body.profile_id,
        requested_by=ctx.user_id,
        message=body.message,
        status=str(RequestStatus.PENDING),
        conversation_ref=sent.get("conversation_ref"),
        core_message_id=sent.get("message_id"),
        expires_at=now() + REQUEST_TTL,
    )
    ctx.session.add(req)
    audit(ctx.session, ctx.org_id, ctx.user_id, "network.contact_requested", body.profile_id)
    await ctx.session.flush()
    await ctx.session.refresh(req)
    return ContactRequestOut.model_validate(req)


async def list_requests(
    ctx: Ctx, status: str | None, limit: int, cursor: str | None
) -> Page[ContactRequestOut]:
    ctx.require(Action.NETWORK)
    stmt = select(NetworkContactRequest)
    if status:
        stmt = stmt.where(NetworkContactRequest.status == status)
    if cursor:
        ts, rid = decode_time_cursor(cursor)
        stmt = stmt.where(
            (NetworkContactRequest.created_at < ts)
            | ((NetworkContactRequest.created_at == ts) & (NetworkContactRequest.id < rid))
        )
    rows = (
        await ctx.session.scalars(
            stmt.order_by(
                NetworkContactRequest.created_at.desc(), NetworkContactRequest.id.desc()
            ).limit(limit + 1)
        )
    ).all()
    nxt = (
        encode_cursor(rows[limit - 1].created_at, rows[limit - 1].id) if len(rows) > limit else None
    )
    return Page(items=[ContactRequestOut.model_validate(r) for r in rows[:limit]], next_cursor=nxt)


async def get_request(ctx: Ctx, request_id: str) -> ContactRequestOut:
    ctx.require(Action.NETWORK)
    req = await ctx.session.get(NetworkContactRequest, request_id)
    if req is None:
        raise Problem(404, "not-found")
    return ContactRequestOut.model_validate(req)


async def withdraw(ctx: Ctx, request_id: str) -> ContactRequestOut:
    ctx.require(Action.NETWORK)
    req = await ctx.session.get(
        NetworkContactRequest, request_id, with_for_update={"key_share": True}
    )
    if req is None:
        raise Problem(404, "not-found")
    if req.status != RequestStatus.PENDING:
        raise Problem(409, "invalid-state", detail="only pending requests can be withdrawn")
    req.status = str(RequestStatus.WITHDRAWN)
    req.decided_at = now()
    audit(ctx.session, ctx.org_id, ctx.user_id, "network.request_withdrawn", request_id)
    return ContactRequestOut.model_validate(req)
