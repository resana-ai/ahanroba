import asyncio
import base64
import hashlib
import json
from dataclasses import dataclass
from typing import Any, Literal

import structlog
from pydantic import BaseModel, Field

from ahanroba_common.grounding import grounded_reasons
from ahanroba_common.ids import new_id
from ahanroba_common.lexicon import (
    CONCEPTS,
    Kind,
    by_key,
    canonical_city,
    canonical_skill,
    concepts_of,
    label,
)
from ahanroba_common.normalize import to_fa_digits
from ahanroba_common.platform import CoreError, CoreUnavailable
from ahanroba_common.queryparse import parse_query
from ahanroba_common.sensitive import detect_sensitive_terms, sensitive_filter_keys
from ahanroba_search.analyzer import analyze, concept_terms, vector_text
from ahanroba_search.container import Services
from ahanroba_search.filters import Filters
from ahanroba_search.index.base import Hit, facet_counts
from ahanroba_search.ranking import merge_reasons, reasons_for, rrf

log = structlog.get_logger()
EXPLICIT_KEYS = (
    "roles",
    "seniority",
    "skills",
    "locations",
    "remote_ok",
    "min_years",
    "industries",
)
SOURCE_LABELS = {
    "cv_upload": ("رزومه‌ی بارگذاری‌شده", "Uploaded CV"),
    "spreadsheet": ("فایل اکسل", "Spreadsheet"),
    "ats_export": ("خروجی ATS", "ATS export"),
    "kadr": ("کادر", "Kadr"),
    "manual": ("ثبت دستی", "Manual"),
    "referral": ("معرفی", "Referral"),
    "resana_network": ("شبکه‌ی رسانا", "Resana network"),
}
CONTACT_LABELS = {"yes": ("قابل تماس", "Contactable"), "no": ("غیرقابل تماس", "Not contactable")}


class SensitiveRejected(Exception):
    def __init__(self, rejected: list[str]) -> None:
        super().__init__("sensitive filter rejected")
        self.rejected = rejected


class SearchExpired(Exception):
    pass


class SearchRequest(BaseModel):
    tenant_id: str
    user_id: str
    query: str = Field(default="", max_length=500)
    scope: Literal["own", "network", "both"] = "own"
    filters: dict[str, Any] = Field(default_factory=dict)
    use_parsed: bool = True
    limit: int = Field(default=20, ge=1, le=50)
    restrict_ids: list[str] | None = None
    locale: Literal["en", "fa"] = "en"


class ParseRequest(BaseModel):
    tenant_id: str
    query: str = Field(min_length=1, max_length=500)
    locale: Literal["en", "fa"] = "en"


@dataclass(frozen=True, slots=True)
class Parsed:
    filters: dict[str, Any]
    semantic_text: str
    degraded: bool


def rejected_terms(query: str, filters: dict[str, Any], model_flags: list[str]) -> list[str]:
    rejected = set(model_flags) | set(sensitive_filter_keys(filters))
    rejected |= {str(a) for a in detect_sensitive_terms(query)}
    for value in filters.values():
        values = value if isinstance(value, list) else [value]
        rejected |= {
            str(a) for v in values if isinstance(v, str) for a in detect_sensitive_terms(v)
        }
    return sorted(rejected)


def _check_sensitive(query: str, filters: dict[str, Any], model_flags: list[str]) -> None:
    rejected = rejected_terms(query, filters, model_flags)
    if rejected:
        raise SensitiveRejected(rejected)


VOCABULARY = {
    "roles": [c.key for c in CONCEPTS if c.kind == Kind.ROLE],
    "seniority": [c.key for c in CONCEPTS if c.kind == Kind.SENIORITY],
    "industries": [c.key for c in CONCEPTS if c.kind == Kind.INDUSTRY],
    "cities": [c.key for c in CONCEPTS if c.kind == Kind.CITY],
}


def _ai_key(kind: str, tenant_id: str, payload: dict[str, Any]) -> str:
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True, default=str)
    return f"ai:{kind}:{tenant_id}:{hashlib.sha256(raw.encode()).hexdigest()}"


async def _remembered(services: Services, key: str) -> dict[str, Any] | None:
    raw = await services.redis.get(key)
    if raw is None:
        return None
    value = json.loads(raw)
    return value if isinstance(value, dict) else None


async def _remember(services: Services, key: str, value: dict[str, Any]) -> None:
    await services.redis.set(
        key, json.dumps(value, ensure_ascii=False), ex=services.settings.ai_cache_ttl_s
    )


_WARMING: set[asyncio.Task[Any]] = set()


def _settled(task: asyncio.Task[Any]) -> None:
    _WARMING.discard(task)
    if not task.cancelled() and task.exception() is not None:
        log.info("ai_warm_failed", error=type(task.exception()).__name__)


async def _within(task: asyncio.Task[Any], deadline_s: float) -> bool:
    done, _ = await asyncio.wait({task}, timeout=deadline_s)
    if not done:
        _WARMING.add(task)
        task.add_done_callback(_settled)
    return bool(done)


async def _parse_with_ai(
    services: Services, key: str, query: str, tenant_id: str, locale: str
) -> dict[str, Any]:
    out, _ = await services.platform.chat_json(
        "prompts/ahanroba/query_parser",
        {"query": query, "vocabulary": VOCABULARY},
        org_id=tenant_id,
        locale=locale,
    )
    await _remember(services, key, out)
    return out


async def _parse_in_time(
    services: Services, key: str, query: str, tenant_id: str, locale: str
) -> dict[str, Any]:
    task = asyncio.create_task(_parse_with_ai(services, key, query, tenant_id, locale))
    if not await _within(task, services.settings.parse_deadline_s):
        raise TimeoutError
    return task.result()


def read_parse(query: str, out: dict[str, Any]) -> tuple[dict[str, Any], str, list[str]]:
    filters = _canonical(dict(out.get("filters") or {}))
    semantic = str(out.get("semantic_text") or query)
    flags = [str(s) for s in out.get("sensitive") or []]
    return filters, semantic, flags


async def parse(services: Services, query: str, tenant_id: str, locale: str) -> Parsed:
    if not query.strip():
        return Parsed({}, "", False)
    degraded = False
    key = _ai_key("parse", tenant_id, {"query": query.strip(), "locale": locale})
    try:
        out = await _remembered(services, key) or await _parse_in_time(
            services, key, query, tenant_id, locale
        )
        filters, semantic, flags = read_parse(query, out)
    except CoreError, CoreUnavailable, KeyError, TypeError, ValueError, TimeoutError:
        local = parse_query(query)
        filters, semantic, flags, degraded = (
            local["filters"],
            local["semantic_text"],
            local["sensitive"],
            True,
        )
    _check_sensitive(query, {}, flags)
    return Parsed(filters, semantic, degraded)


def _concept_key(kind: Kind, value: str) -> str | None:
    if by_key(kind, value) is not None:
        return value
    found = concepts_of(value, kind)
    return found[0].key if found else None


def _canonical(filters: dict[str, Any]) -> dict[str, Any]:
    out = dict(filters)
    if out.get("skills"):
        out["skills"] = sorted({canonical_skill(str(s)) for s in out["skills"]})
    if out.get("locations"):
        out["locations"] = sorted({canonical_city(str(c)) or str(c) for c in out["locations"]})
    for name, kind in (("roles", Kind.ROLE), ("industries", Kind.INDUSTRY)):
        if out.get(name):
            out[name] = sorted({k for v in out[name] if (k := _concept_key(kind, str(v)))})
    if out.get("seniority"):
        out["seniority"] = _concept_key(Kind.SENIORITY, str(out["seniority"]))
    return out


def merge_filters(
    parsed: dict[str, Any], explicit: dict[str, Any], use_parsed: bool
) -> dict[str, Any]:
    merged = {k: v for k, v in parsed.items() if k in EXPLICIT_KEYS} if use_parsed else {}
    for key, value in _canonical(explicit).items():
        if value in (None, [], ""):
            continue
        merged[key] = value
    return merged


def _cursor(offset: int | None, network: str | None) -> str | None:
    if offset is None and network is None:
        return None
    raw = json.dumps({"o": offset, "n": network}).encode()
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def _decode(cursor: str | None) -> tuple[int | None, str | None]:
    if not cursor:
        return 0, None
    try:
        data = json.loads(base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4)))
        return data.get("o"), data.get("n")
    except (ValueError, TypeError) as exc:
        raise SearchExpired from exc


def experience_label(bucket: str, locale: str) -> str:
    low, _, high = bucket.partition("-")
    if locale != "fa":
        return f"{low}–{high} yrs" if high else f"{bucket} yrs"
    if high:
        return f"{to_fa_digits(low)} تا {to_fa_digits(high)} سال"
    return f"{to_fa_digits(bucket.rstrip('+'))} سال و بیشتر"


def _facets(docs: list[dict[str, Any]], locale: str) -> dict[str, list[dict[str, Any]]]:
    idx = 0 if locale == "fa" else 1
    counts = facet_counts(docs)
    labels = {
        "skills": lambda k: label(Kind.SKILL, k, locale),
        "city": lambda k: label(Kind.CITY, k, locale),
        "sources": lambda k: SOURCE_LABELS.get(k, (k, k))[idx],
        "contactable": lambda k: CONTACT_LABELS.get(k, (k, k))[idx],
        "experience": lambda k: experience_label(k, locale),
    }
    return {
        name: [{"key": k, "label": labels[name](k), "count": n} for k, n in counter.most_common(12)]
        for name, counter in counts.items()
        if counter
    }


async def _vector(services: Services, text: str) -> list[float] | None:
    try:
        vectors = await asyncio.wait_for(
            services.platform.embeddings([text]), services.settings.vector_deadline_s
        )
    except CoreError, CoreUnavailable, TimeoutError:
        return None
    return vectors[0] if vectors else None


async def _rerank(
    services: Services, query: str, hits: list[Hit], docs: dict[str, dict[str, Any]]
) -> tuple[list[Hit], bool]:
    head = [h for h in hits[: services.settings.rerank_top] if h.talent_id in docs]
    if len(head) < 2 or not query.strip():
        return hits, False
    try:
        order = await asyncio.wait_for(
            services.platform.rerank(query, [vector_text(docs[h.talent_id]) for h in head]),
            services.settings.vector_deadline_s,
        )
    except CoreError, CoreUnavailable, TimeoutError:
        return hits, True
    reranked = [Hit(head[i].talent_id, round(score, 6)) for i, score in order if 0 <= i < len(head)]
    seen = {h.talent_id for h in reranked}
    return reranked + [h for h in head if h.talent_id not in seen] + hits[len(head) :], False


async def _own(
    services: Services, req: SearchRequest, parsed: Parsed, filters: Filters
) -> tuple[list[Hit], bool]:
    pool = services.settings.candidate_pool
    text = req.query or parsed.semantic_text
    terms = (
        analyze(text)
        + concept_terms(Kind.SKILL, filters.skills)
        + concept_terms(Kind.ROLE, filters.roles)
    )
    if not terms:
        return await services.index.browse(req.tenant_id, filters, pool), False
    lexical = await services.index.lexical(req.tenant_id, terms, filters, pool)
    vector = await _vector(services, req.query or text)
    degraded = vector is None
    semantic: list[Hit] = []
    if vector is not None:
        semantic = [
            h
            for h in await services.index.semantic(req.tenant_id, vector, filters, pool)
            if h.score >= services.settings.vector_min_score
        ]
    fused = rrf(lexical, semantic)
    if not fused:
        return [], degraded
    docs = await services.index.docs(
        req.tenant_id, [h.talent_id for h in fused[: services.settings.rerank_top]]
    )
    reranked, rerank_failed = await _rerank(services, req.query, fused, docs)
    return reranked, degraded or rerank_failed


async def _network(
    services: Services, req: SearchRequest, filters: Filters, cursor: str | None
) -> dict[str, Any]:
    params: dict[str, Any] = {"q": req.query, "limit": req.limit}
    if filters.skills:
        params["skills"] = ",".join(filters.skills)
    if filters.roles:
        params["roles"] = ",".join(filters.roles)
    if filters.locations:
        params["city"] = ",".join(filters.locations)
    if filters.remote_ok is not None:
        params["remote_ok"] = filters.remote_ok
    if filters.min_years is not None:
        params["min_years"] = filters.min_years
    if cursor:
        params["cursor"] = cursor
    try:
        raw = await services.platform.search_talent(params, org_id=req.tenant_id)
    except CoreError, CoreUnavailable:
        return {"total": 0, "items": [], "available": False, "next": None}
    items = [
        {
            "network_ref": f"network:{p['profile_id']}",
            "headline": p.get("headline"),
            "city": p.get("city"),
            "remote_ok": p.get("remote_ok"),
            "experience_years": p.get("experience_years"),
            "skills": p.get("skills") or [],
            "industries": p.get("industries") or [],
            "summary": p.get("summary"),
            "visible_fields": p.get("visible_fields") or [],
        }
        for p in raw.get("items", [])
    ]
    return {
        "total": int(raw.get("total", len(items))),
        "items": items,
        "available": True,
        "next": raw.get("next_cursor"),
    }


async def _explain(
    services: Services, tenant_id: str, filters: Filters, doc: dict[str, Any], locale: str
) -> list[dict[str, Any]]:
    facts = {
        k: doc.get(k) for k in ("headline", "skills", "experience_years", "industries", "city")
    }
    key = _ai_key(
        "explain", tenant_id, {"filters": filters.as_dict(), "record": facts, "locale": locale}
    )
    cached = await _remembered(services, key)
    if cached is not None:
        return grounded_reasons(cached.get("reasons"), facts)
    try:
        out, _ = await services.platform.chat_json(
            "prompts/ahanroba/result_explainer",
            {"filters": filters.as_dict(), "record": facts},
            org_id=tenant_id,
            locale=locale,
        )
    except CoreError, CoreUnavailable:
        return []
    reasons = grounded_reasons(out.get("reasons"), facts)
    await _remember(services, key, {"reasons": reasons})
    return reasons


async def _explain_all(
    services: Services,
    tenant_id: str,
    filters: Filters,
    docs: dict[str, dict[str, Any]],
    locale: str,
) -> dict[str, list[dict[str, Any]]]:
    if not docs:
        return {}
    tasks = {
        tid: asyncio.create_task(_explain(services, tenant_id, filters, doc, locale))
        for tid, doc in docs.items()
    }
    done, pending = await asyncio.wait(tasks.values(), timeout=services.settings.explain_deadline_s)
    for task in pending:
        _WARMING.add(task)
        task.add_done_callback(_settled)
    return {
        tid: task.result()
        for tid, task in tasks.items()
        if task in done and not task.cancelled() and task.exception() is None
    }


async def _page_items(
    services: Services, state: dict[str, Any], offset: int
) -> tuple[list[dict[str, Any]], int | None]:
    ranked: list[list[Any]] = state["own"]
    limit = int(state["limit"])
    window = ranked[offset : offset + limit]
    filters = Filters.from_dict(state["filters"])
    docs = await services.index.docs(state["tenant_id"], [tid for tid, _ in window])
    explain = (
        []
        if state["degraded"]
        else [
            tid
            for position, (tid, _) in enumerate(window)
            if offset + position < services.settings.explain_top and tid in docs
        ]
    )
    explained = await _explain_all(
        services, state["tenant_id"], filters, {tid: docs[tid] for tid in explain}, state["locale"]
    )
    items: list[dict[str, Any]] = []
    for tid, score in window:
        doc = docs.get(tid)
        if doc is None:
            continue
        reasons = reasons_for(doc, filters, state["locale"])
        if tid in explained:
            reasons = merge_reasons(reasons, explained[tid])
        items.append({"talent_id": tid, "score": score, "reasons": reasons})
    nxt = offset + limit if offset + limit < len(ranked) else None
    return items, nxt


def _key(search_id: str) -> str:
    return f"search:{search_id}"


async def search(services: Services, req: SearchRequest) -> dict[str, Any]:
    _check_sensitive(req.query, req.filters, [])
    parsed = (
        await parse(services, req.query, req.tenant_id, req.locale)
        if req.use_parsed
        else Parsed({}, req.query, False)
    )
    merged = merge_filters(parsed.filters, req.filters, req.use_parsed)
    filters = Filters.from_dict({**req.filters, **merged}, req.restrict_ids)
    search_id = new_id("srch")
    degraded = parsed.degraded
    ranked: list[Hit] = []
    facets: dict[str, Any] = {}
    if req.scope in {"own", "both"}:
        ranked, own_degraded = await _own(services, req, parsed, filters)
        degraded = degraded or own_degraded
        facet_docs = await services.index.docs(
            req.tenant_id, [h.talent_id for h in ranked[: services.settings.candidate_pool]]
        )
        facets = _facets(list(facet_docs.values()), req.locale)
    network = (
        await _network(services, req, filters, None) if req.scope in {"network", "both"} else None
    )
    state = {
        "tenant_id": req.tenant_id,
        "user_id": req.user_id,
        "query": req.query,
        "scope": req.scope,
        "limit": req.limit,
        "locale": req.locale,
        "filters": {**req.filters, **merged},
        "restrict_ids": req.restrict_ids,
        "parsed_filters": parsed.filters,
        "semantic_text": parsed.semantic_text,
        "own": [[h.talent_id, round(h.score, 6)] for h in ranked],
        "facets": facets,
        "degraded": degraded,
    }
    await services.redis.set(
        _key(search_id), json.dumps(state, ensure_ascii=False), ex=services.settings.cache_ttl_s
    )
    items, nxt = (
        await _page_items(services, state, 0) if req.scope in {"own", "both"} else ([], None)
    )
    log.info(
        "search_done",
        tenant_id=req.tenant_id,
        scope=req.scope,
        own_total=len(ranked),
        degraded=degraded,
    )
    return {
        "search_id": search_id,
        "parsed_filters": {**parsed.filters, **merged},
        "semantic_text": parsed.semantic_text,
        "own": {"total": len(ranked), "items": items, "facets": facets}
        if req.scope in {"own", "both"}
        else None,
        "network": {k: v for k, v in network.items() if k != "next"}
        if network is not None
        else None,
        "next_cursor": _cursor(nxt, network["next"] if network else None),
        "degraded": degraded,
    }


async def page(
    services: Services, search_id: str, cursor: str | None, tenant_id: str, user_id: str
) -> dict[str, Any]:
    raw = await services.redis.get(_key(search_id))
    if raw is None:
        raise SearchExpired
    state = json.loads(raw)
    if state["tenant_id"] != tenant_id or state["user_id"] != user_id:
        raise SearchExpired
    offset, net_cursor = _decode(cursor)
    own_items: list[dict[str, Any]] = []
    nxt: int | None = None
    if offset is not None and state["scope"] in {"own", "both"}:
        own_items, nxt = await _page_items(services, state, offset)
    network = None
    if net_cursor and state["scope"] in {"network", "both"}:
        req = SearchRequest(
            tenant_id=tenant_id,
            user_id=user_id,
            query=state["query"],
            scope=state["scope"],
            limit=state["limit"],
            locale=state["locale"],
        )
        network = await _network(services, req, Filters.from_dict(state["filters"]), net_cursor)
    return {
        "search_id": search_id,
        "parsed_filters": state["parsed_filters"],
        "semantic_text": state["semantic_text"],
        "own": {"total": len(state["own"]), "items": own_items, "facets": state["facets"]}
        if state["scope"] != "network"
        else None,
        "network": {k: v for k, v in network.items() if k != "next"}
        if network is not None
        else None,
        "next_cursor": _cursor(nxt, network["next"] if network else None),
        "degraded": state["degraded"],
    }


async def count_matching(
    services: Services,
    tenant_id: str,
    query: str,
    filters: dict[str, Any],
    since: str | None,
    *,
    restrict_ids: list[str] | None = None,
) -> int:
    _check_sensitive(query, filters, [])
    if restrict_ids == [] or (
        restrict_ids is None and (filters.get("pool_id") or filters.get("tag_ids"))
    ):
        return 0
    parsed = await parse(services, query, tenant_id, "en")
    merged = merge_filters(parsed.filters, filters, use_parsed=not filters)
    data = {**filters, **merged}
    if since:
        data["created_after"] = since
    req = SearchRequest(tenant_id=tenant_id, user_id="system", query=query, filters=data)
    ranked, _ = await _own(services, req, parsed, Filters.from_dict(data, restrict_ids))
    return len(ranked)
