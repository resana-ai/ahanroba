from datetime import timedelta
from typing import Any

import httpx
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from ahanroba_api.context import Ctx
from ahanroba_api.domain.enums import PoolVisibility, RequestStatus, SearchScope
from ahanroba_api.domain.records import matches_off_limits
from ahanroba_api.domain.roles import Action
from ahanroba_api.models import (
    NetworkContactRequest,
    NetworkView,
    Pool,
    PoolMembership,
    TalentRecord,
    TalentTag,
)
from ahanroba_api.schemas.work import (
    NetworkResult,
    NetworkSection,
    OwnResult,
    OwnSection,
    ParseIn,
    ParseOut,
    SearchIn,
    SearchOut,
)
from ahanroba_api.services import talent as talent_svc
from ahanroba_api.services.core import audit, now
from ahanroba_common.crypto import body_hash
from ahanroba_common.errors import Problem
from ahanroba_common.lexicon import filter_labels
from ahanroba_common.paths import segment
from ahanroba_common.ratelimit import Limit, LimitState, enforce
from ahanroba_common.sensitive import detect_sensitive_terms, sensitive_filter_keys

SEARCH_LIMIT = Limit("search", 60, 60)
NETWORK_SEARCH_LIMIT = Limit("search_network", 20, 60)
FREE_REVIEW_DAYS = 30


def reject_sensitive(query: str, filters: dict[str, Any]) -> None:
    keys = sensitive_filter_keys(filters)
    terms = [str(a) for a in detect_sensitive_terms(query)]
    for value in filters.values():
        if isinstance(value, str):
            terms.extend(str(a) for a in detect_sensitive_terms(value))
        elif isinstance(value, list):
            for v in value:
                if isinstance(v, str):
                    terms.extend(str(a) for a in detect_sensitive_terms(v))
    if keys or terms:
        raise Problem(
            422,
            "sensitive-filter-rejected",
            detail="Search and ranking never use gender, age, marital status, religion, ethnicity, military service or photos.",
            rejected=sorted(set(keys) | set(terms)),
        )


async def _call(
    ctx: Ctx,
    method: str,
    path: str,
    payload: dict[str, Any] | None = None,
    params: dict[str, Any] | None = None,
) -> dict[str, Any]:
    try:
        if method == "POST":
            resp = await ctx.services.search.post(path, payload or {})
        else:
            resp = await ctx.services.search.get(path, params)
    except httpx.HTTPError as exc:
        raise Problem(503, "search-unavailable") from exc
    if resp.status_code == 404:
        raise Problem(404, "not-found", detail="search results expired; run the search again")
    if resp.status_code == 422:
        body = resp.json()
        raise Problem(
            422,
            str(body.get("code", "validation-error")).replace("_", "-"),
            detail=body.get("detail"),
            rejected=body.get("rejected"),
        )
    if resp.status_code >= 400:
        raise Problem(503, "search-unavailable")
    result: dict[str, Any] = resp.json()
    return result


async def restricted_talent_ids(
    session: AsyncSession, tenant_id: str, user_id: str, filters: dict[str, Any]
) -> list[str] | None:
    restrict: set[str] | None = None
    if pool_id := filters.get("pool_id"):
        if not isinstance(pool_id, str):
            return []
        members = (
            select(PoolMembership.talent_ref)
            .join(Pool, Pool.id == PoolMembership.pool_id)
            .where(
                PoolMembership.tenant_id == tenant_id,
                Pool.tenant_id == tenant_id,
                Pool.id == pool_id,
                or_(Pool.visibility == PoolVisibility.TEAM, Pool.owner_id == user_id),
            )
        )
        restrict = set(await session.scalars(members))
    if tag_ids := filters.get("tag_ids"):
        if not isinstance(tag_ids, list) or not all(isinstance(t, str) for t in tag_ids):
            return []
        tagged = select(TalentTag.talent_id).where(
            TalentTag.tenant_id == tenant_id, TalentTag.tag_id.in_(tag_ids)
        )
        ids = set(await session.scalars(tagged))
        restrict = ids if restrict is None else restrict & ids
    return sorted(restrict) if restrict is not None else None


async def _hydrate(ctx: Ctx, raw: dict[str, Any]) -> SearchOut:
    own_raw = raw.get("own")
    own: OwnSection | None = None
    if own_raw is not None:
        hits = {h["talent_id"]: h for h in own_raw.get("items", [])}
        records = (
            await ctx.session.scalars(
                select(TalentRecord).where(
                    TalentRecord.id.in_(list(hits)), TalentRecord.merged_into.is_(None)
                )
            )
        ).all()
        by_id = {r.id: r for r in records}
        summaries = {s.id: s for s in await talent_svc.summaries(ctx, records)}
        off_names = await talent_svc.off_limits_names(ctx.session)
        memberships: dict[str, list[str]] = {}
        for ref, pool_id in (
            await ctx.session.execute(
                select(PoolMembership.talent_ref, PoolMembership.pool_id).where(
                    PoolMembership.talent_ref.in_(list(hits))
                )
            )
        ).all():
            memberships.setdefault(ref, []).append(pool_id)
        items = [
            OwnResult(
                **summaries[tid].model_dump(),
                score=float(h.get("score", 0)),
                reasons=h.get("reasons", []),
                off_limits_company=matches_off_limits(list(by_id[tid].companies or []), off_names),
                pool_ids=memberships.get(tid, []),
            )
            for tid, h in hits.items()
            if tid in summaries
        ]
        own = OwnSection(
            total=int(own_raw.get("total", len(items))),
            items=items,
            facets=own_raw.get("facets", {}),
        )
    net_raw = raw.get("network")
    network: NetworkSection | None = None
    if net_raw is not None:
        refs = [i["network_ref"] for i in net_raw.get("items", [])]
        profile_ids = [r.removeprefix("network:") for r in refs]
        cutoff = now() - timedelta(days=FREE_REVIEW_DAYS)
        viewed = set(
            (
                await ctx.session.scalars(
                    select(NetworkView.resana_profile_id).where(
                        NetworkView.user_id == ctx.user_id,
                        NetworkView.resana_profile_id.in_(profile_ids),
                        NetworkView.viewed_at > cutoff,
                    )
                )
            ).all()
        )
        requests = dict(
            (
                await ctx.session.execute(
                    select(
                        NetworkContactRequest.resana_profile_id, NetworkContactRequest.status
                    ).where(
                        NetworkContactRequest.resana_profile_id.in_(profile_ids),
                        or_(
                            NetworkContactRequest.status == RequestStatus.PENDING,
                            NetworkContactRequest.status == RequestStatus.ACCEPTED,
                        ),
                    )
                )
            ).all()
        )
        items_n = []
        for item in net_raw.get("items", []):
            pid = item["network_ref"].removeprefix("network:")
            status = requests.get(pid)
            items_n.append(
                NetworkResult(
                    **{
                        k: v
                        for k, v in item.items()
                        if k in NetworkResult.model_fields
                        and k not in {"viewed", "request_status", "contactability"}
                    },
                    viewed=pid in viewed,
                    request_status=status,
                    contactability={
                        "request": "pending"
                        if status == RequestStatus.PENDING
                        else ("accepted" if status else "allowed")
                    },
                )
            )
        network = NetworkSection(
            total=int(net_raw.get("total", len(items_n))),
            items=items_n,
            available=bool(net_raw.get("available", True)),
        )
    parsed = raw.get("parsed_filters", {})
    return SearchOut(
        search_id=raw["search_id"],
        parsed_filters=parsed,
        filter_labels=filter_labels(parsed, ctx.lang),
        semantic_text=raw.get("semantic_text"),
        own=own,
        network=network,
        next_cursor=raw.get("next_cursor"),
        degraded=bool(raw.get("degraded")),
    )


async def search(ctx: Ctx, body: SearchIn) -> tuple[SearchOut, LimitState]:
    ctx.require(Action.VIEW_RECORDS)
    filters = body.filters.model_dump(exclude_none=True) if body.filters else {}
    extra = body.filters.model_extra if body.filters and body.filters.model_extra else {}
    filters.update(extra)
    reject_sensitive(body.query, filters)
    scope = body.scope
    if scope != SearchScope.OWN and not ctx.can(Action.NETWORK):
        scope = SearchScope.OWN
    rule = NETWORK_SEARCH_LIMIT if scope != SearchScope.OWN else SEARCH_LIMIT
    state = await enforce(ctx.services.redis, rule, f"{ctx.org_id}:{ctx.user_id}")
    payload = {
        "tenant_id": ctx.org_id,
        "user_id": ctx.user_id,
        "query": body.query,
        "scope": str(scope),
        "filters": filters,
        "use_parsed": body.use_parsed,
        "limit": body.limit,
        "restrict_ids": await restricted_talent_ids(ctx.session, ctx.org_id, ctx.user_id, filters),
        "locale": ctx.lang,
    }
    raw = await _call(ctx, "POST", "/internal/v1/search", payload)
    audit(
        ctx.session,
        ctx.org_id,
        ctx.user_id,
        "search.performed",
        raw.get("search_id"),
        query_hash=body_hash(body.query.encode())[:16],
        scope=str(scope),
    )
    return await _hydrate(ctx, raw), state


async def page(ctx: Ctx, search_id: str, cursor: str | None) -> SearchOut:
    ctx.require(Action.VIEW_RECORDS)
    await enforce(ctx.services.redis, SEARCH_LIMIT, f"{ctx.org_id}:{ctx.user_id}")
    safe_id = segment(search_id)
    if not safe_id:
        raise Problem(422, "validation-error", detail="Invalid search_id")
    raw = await _call(
        ctx,
        "GET",
        f"/internal/v1/search/{safe_id}",
        params={"cursor": cursor, "tenant_id": ctx.org_id, "user_id": ctx.user_id},
    )
    return await _hydrate(ctx, raw)


async def parse(ctx: Ctx, body: ParseIn) -> ParseOut:
    ctx.require(Action.VIEW_RECORDS)
    reject_sensitive(body.query, {})
    raw = await _call(
        ctx,
        "POST",
        "/internal/v1/search/parse",
        {"query": body.query, "tenant_id": ctx.org_id, "locale": ctx.lang},
    )
    return ParseOut(
        parsed_filters=raw["parsed_filters"],
        filter_labels=filter_labels(raw["parsed_filters"], ctx.lang),
        semantic_text=raw.get("semantic_text", ""),
        degraded=bool(raw.get("degraded")),
    )
