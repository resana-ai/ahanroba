import json
from collections import defaultdict
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Query
from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from ahanroba_api.container import Services
from ahanroba_api.context import ServiceDep, ServicesDep
from ahanroba_api.db import tenant_session
from ahanroba_api.domain.enums import (
    ImportStatus,
    LawfulBasis,
    MergeStatus,
    MissionStatus,
    PoolSource,
    RecordStatus,
)
from ahanroba_api.domain.records import freshness_warning, matches_off_limits, resume_age_label
from ahanroba_api.internal.schemas import (
    AlertRunIn,
    BatchPatch,
    ChunkIn,
    DocsIn,
    FinalizeIn,
    MatchKeysIn,
    MissionFinalizeIn,
    MissionPatch,
    ScreenIn,
    ShortlistIn,
)
from ahanroba_api.models import (
    ContactPoint,
    ImportBatch,
    ImportChunk,
    ImportFile,
    MergeSuggestion,
    PoolMembership,
    SavedSearch,
    ShortlistItem,
    SourcingMission,
    TalentRecord,
    TalentTag,
)
from ahanroba_api.services import contactability as cty
from ahanroba_api.services import talent as talent_svc
from ahanroba_api.services.core import (
    audit,
    emit,
    emit_index,
    notify,
    now,
    org_locale,
    org_settings,
    org_text,
    record_capacity,
)
from ahanroba_api.services.mission_recovery import ready_for_retry
from ahanroba_api.services.search import restricted_talent_ids
from ahanroba_api.services.talent import off_limits_names, sources_for
from ahanroba_common.crypto import body_hash
from ahanroba_common.errors import Problem
from ahanroba_common.events import ShortlistReady, ShortlistSources, TalentImported, Topics
from ahanroba_common.ids import new_id
from ahanroba_common.mission_retry import RETRY_AFTER, retry_mode
from ahanroba_common.pagination import decode_time_cursor, encode_cursor
from ahanroba_common.platform import CoreError, CoreUnavailable

router = APIRouter(prefix="/internal/v1", tags=["internal"], include_in_schema=False)
_BATCH_FLOW = {
    ImportStatus.PROCESSING: {
        ImportStatus.MAPPING,
        ImportStatus.READY_TO_COMMIT,
        ImportStatus.FAILED,
        ImportStatus.PROCESSING,
    },
    ImportStatus.MAPPING: {ImportStatus.FAILED},
    ImportStatus.COMMITTING: {ImportStatus.COMMITTED, ImportStatus.FAILED, ImportStatus.COMMITTING},
}


@asynccontextmanager
async def scoped(services: Services, tenant_id: str) -> AsyncIterator[AsyncSession]:
    async with tenant_session(services.sessionmaker, tenant_id) as session:
        yield session


async def _batch(session: AsyncSession, batch_id: str) -> ImportBatch:
    batch = await session.scalar(
        select(ImportBatch).where(ImportBatch.id == batch_id).with_for_update(key_share=True)
    )
    if batch is None:
        raise Problem(404, "not-found")
    return batch


@router.get("/imports/{batch_id}")
async def get_batch(
    batch_id: str, services: ServicesDep, _: ServiceDep, tenant_id: Annotated[str, Query()]
) -> dict[str, Any]:
    async with scoped(services, tenant_id) as session:
        batch = await session.get(ImportBatch, batch_id)
        if batch is None:
            raise Problem(404, "not-found")
        files = (
            await session.scalars(
                select(ImportFile)
                .where(ImportFile.batch_id == batch_id)
                .order_by(ImportFile.created_at)
            )
        ).all()
        settings, _s = await org_settings(session, tenant_id)
        return {
            "id": batch.id,
            "tenant_id": tenant_id,
            "status": batch.status,
            "created_by": batch.created_by,
            "source_type": batch.source_type,
            "declared_basis": batch.declared_basis,
            "mapping": batch.mapping,
            "mapping_proposal": batch.mapping_proposal,
            "dropped_columns": list(batch.dropped_columns or []),
            "retention_months": settings.retention_months,
            "files": [
                {
                    "id": f.id,
                    "filename": f.filename,
                    "kind": f.kind,
                    "size": f.size,
                    "s3_key": f.s3_key,
                    "sha256": f.file_sha256,
                    "status": f.status,
                }
                for f in files
            ],
        }


@router.patch("/imports/{batch_id}")
async def patch_batch(
    batch_id: str, body: BatchPatch, services: ServicesDep, _: ServiceDep
) -> dict[str, Any]:
    async with scoped(services, body.tenant_id) as session:
        batch = await _batch(session, batch_id)
        if batch.status in {ImportStatus.CANCELLED, ImportStatus.REVERTED}:
            return {"status": batch.status, "cancelled": True}
        if body.status is not None:
            allowed = _BATCH_FLOW.get(ImportStatus(batch.status), set())
            if body.status not in allowed:
                raise Problem(409, "invalid-state", status_now=batch.status, requested=body.status)
            batch.status = body.status
        for key in (
            "progress",
            "stats",
            "mapping_proposal",
            "preview_rows",
            "errors_file_key",
            "error_summary",
            "dropped_columns",
        ):
            value = getattr(body, key)
            if value is not None:
                setattr(batch, key, value)
        if body.file_status:
            for f in (
                await session.scalars(select(ImportFile).where(ImportFile.batch_id == batch_id))
            ).all():
                if f.id in body.file_status:
                    f.status = body.file_status[f.id]
        batch.bump()
        if body.status == ImportStatus.READY_TO_COMMIT.value:
            notify(
                session,
                body.tenant_id,
                [batch.created_by],
                "import_ready",
                link=f"/imports/{batch_id}",
            )
        if body.status == ImportStatus.MAPPING.value:
            notify(
                session,
                body.tenant_id,
                [batch.created_by],
                "import_mapping",
                link=f"/imports/{batch_id}",
            )
        return {"status": batch.status, "cancelled": False}


@router.post("/imports/{batch_id}/match-keys")
async def match_keys(
    batch_id: str, body: MatchKeysIn, services: ServicesDep, _: ServiceDep
) -> dict[str, Any]:
    async with scoped(services, body.tenant_id) as session:
        hashes = [c["hash"] for c in body.contacts if c.get("hash")]
        contacts: dict[str, str] = {}
        if hashes:
            rows = await session.execute(
                select(ContactPoint.value_hash, ContactPoint.talent_id).where(
                    ContactPoint.value_hash.in_(hashes)
                )
            )
            contacts = {h: tid for h, tid in rows.all()}
        names: dict[str, list[str]] = defaultdict(list)
        if body.name_keys:
            for key, tid in (
                await session.execute(
                    select(TalentRecord.name_key, TalentRecord.id).where(
                        TalentRecord.name_key.in_(body.name_keys),
                        TalentRecord.merged_into.is_(None),
                    )
                )
            ).all():
                if key:
                    names[key].append(tid)
        return {"contacts": contacts, "names": dict(names)}


def _suggestion_score(a: TalentRecord, b: TalentRecord) -> tuple[float, list[dict[str, Any]]]:
    signals: list[dict[str, Any]] = [{"kind": "name", "value": a.name_key}]
    score = 0.5
    shared_companies = set(a.companies or []) & set(b.companies or [])
    if shared_companies:
        signals.append({"kind": "company", "value": sorted(shared_companies)[0]})
        score += 0.2
    skills_a, skills_b = set(a.skills or []), set(b.skills or [])
    if skills_a and skills_b:
        overlap = len(skills_a & skills_b) / len(skills_a | skills_b)
        if overlap >= 0.3:
            signals.append({"kind": "skills", "value": round(overlap, 2)})
            score += 0.2 * overlap
    if a.location and a.location == b.location:
        signals.append({"kind": "city", "value": a.location})
        score += 0.1
    return round(min(score, 0.99), 3), signals


async def _suggest(session: AsyncSession, tenant_id: str, ids: list[str]) -> int:
    created = 0
    records = (
        await session.scalars(
            select(TalentRecord).where(TalentRecord.id.in_(ids), TalentRecord.name_key.is_not(None))
        )
    ).all()
    for r in records:
        if not r.name_key:
            continue
        others = (
            await session.scalars(
                select(TalentRecord).where(
                    TalentRecord.name_key == r.name_key,
                    TalentRecord.id != r.id,
                    TalentRecord.merged_into.is_(None),
                )
            )
        ).all()
        for o in others:
            a, b = sorted([r.id, o.id])
            exists = await session.scalar(
                select(MergeSuggestion.id).where(MergeSuggestion.a == a, MergeSuggestion.b == b)
            )
            if exists:
                continue
            score, signals = _suggestion_score(r, o)
            session.add(
                MergeSuggestion(
                    id=new_id("ms"),
                    tenant_id=tenant_id,
                    a=a,
                    b=b,
                    signals=signals,
                    score=score,
                    status=str(MergeStatus.PENDING),
                )
            )
            await session.flush()
            created += 1
    return created


@router.post("/imports/{batch_id}/chunks/{chunk_no}")
async def commit_chunk(
    batch_id: str, chunk_no: int, body: ChunkIn, services: ServicesDep, _: ServiceDep
) -> dict[str, Any]:
    async with scoped(services, body.tenant_id) as session:
        batch = await _batch(session, batch_id)
        prior = await session.get(ImportChunk, (batch_id, chunk_no))
        if prior is not None:
            return {**prior.result, "replayed": True}
        if batch.status != ImportStatus.COMMITTING:
            raise Problem(409, "import-not-committable", status_now=batch.status)
        settings, _s = await org_settings(session, body.tenant_id)
        created: list[str] = []
        merged: list[str] = []
        failed: list[dict[str, Any]] = []
        capacity = await record_capacity(services, session, body.tenant_id)
        for item in body.records:
            try:
                async with session.begin_nested():
                    tid, outcome = await talent_svc.ingest_record(
                        session,
                        cipher=services.cipher,
                        hash_key=services.hash_key,
                        tenant_id=body.tenant_id,
                        batch_id=batch_id,
                        owner_id=batch.created_by,
                        item=item,
                        allow_create=len(created) < capacity,
                        basis=batch.declared_basis,
                        retention_months=settings.retention_months,
                    )
            except Problem as exc:
                failed.append({"row_ref": item.get("row_ref"), "error": exc.slug})
                continue
            except Exception as exc:
                failed.append({"row_ref": item.get("row_ref"), "error": type(exc).__name__})
                continue
            (created if outcome == "created" else merged).append(tid)
        touched = sorted(set(created) | set(merged))
        await session.flush()
        await cty.recompute(session, body.tenant_id, touched)
        suggestions = await _suggest(session, body.tenant_id, created)
        result = {
            "created": len(created),
            "merged": len(merged),
            "failed": len(failed),
            "failures": failed,
            "suggestions": suggestions,
            "talent_ids": touched,
        }
        session.add(
            ImportChunk(
                tenant_id=body.tenant_id, batch_id=batch_id, chunk_no=chunk_no, result=result
            )
        )
        batch.progress = {
            **(batch.progress or {}),
            "chunks_done": int((batch.progress or {}).get("chunks_done", 0)) + 1,
        }
        return result


@router.post("/imports/{batch_id}/finalize")
async def finalize_batch(
    batch_id: str, body: FinalizeIn, services: ServicesDep, _: ServiceDep
) -> dict[str, Any]:
    async with scoped(services, body.tenant_id) as session:
        batch = await _batch(session, batch_id)
        if batch.status == ImportStatus.COMMITTED:
            return {"status": batch.status, "stats": batch.stats}
        if batch.status != ImportStatus.COMMITTING:
            raise Problem(409, "import-not-committable", status_now=batch.status)
        chunks = (
            await session.scalars(select(ImportChunk).where(ImportChunk.batch_id == batch_id))
        ).all()
        created = sum(int(c.result.get("created", 0)) for c in chunks)
        merged = sum(int(c.result.get("merged", 0)) for c in chunks)
        failed = sum(int(c.result.get("failed", 0)) for c in chunks) + int(
            body.stats.get("failed", 0)
        )
        unknown = (
            created + merged
            if (batch.declared_basis or {}).get("lawful_basis") == LawfulBasis.UNKNOWN
            else 0
        )
        batch.stats = {
            **(batch.stats or {}),
            **body.stats,
            "created": created,
            "merged": merged,
            "failed": failed,
            "unknown_basis": unknown,
        }
        batch.status = str(ImportStatus.COMMITTED)
        batch.committed_at = now()
        batch.progress = {**(batch.progress or {}), "stage": "committed"}
        batch.bump()
        emit(
            session,
            "ahanroba.talent.imported",
            TalentImported(
                batch_id=batch_id,
                tenant_id=body.tenant_id,
                created=created,
                merged=merged,
                failed=failed,
                unknown_basis=unknown,
                source_type=batch.source_type,
            ),
            tenant_id=body.tenant_id,
            key=batch_id,
        )
        audit(
            session,
            body.tenant_id,
            batch.created_by,
            "import.committed",
            batch_id,
            created=created,
            merged=merged,
            failed=failed,
        )
        notify(
            session,
            body.tenant_id,
            [batch.created_by],
            "import_finished",
            params={"created": created, "merged": merged},
            link=f"/imports/{batch_id}",
        )
        return {"status": batch.status, "stats": batch.stats}


def _doc(
    r: TalentRecord,
    states: dict[str, tuple[str, str]],
    tags: list[str],
    sources: list[str],
    pools: list[str],
) -> dict[str, Any]:
    exp_titles = [str(e.get("title", "")) for e in (r.experiences or [])]
    text = " ".join(
        filter(
            None,
            [
                r.headline,
                r.summary,
                " ".join(exp_titles),
                " ".join(r.companies or []),
                (r.resume_text or "")[:4000],
            ],
        )
    )
    return {
        "id": r.id,
        "tenant_id": r.tenant_id,
        "name_fa": r.name_fa,
        "name_en": r.name_en,
        "name_key": r.name_key,
        "headline": r.headline,
        "city": r.location,
        "remote_ok": r.remote_ok,
        "experience_years": r.experience_years,
        "skills": list(r.skills or []),
        "industries": list(r.industries or []),
        "companies": list(r.companies or []),
        "experiences": [
            {
                "title": e.get("title"),
                "company": e.get("company"),
                "from": e.get("from"),
                "to": e.get("to"),
            }
            for e in (r.experiences or [])
        ],
        "text": text,
        "status": r.status,
        "primary_source": r.primary_source,
        "primary_basis": r.primary_basis,
        "sources": sorted(set(sources)) or [r.primary_source],
        "tags": tags,
        "pools": pools,
        "contactability": {ch: s for ch, (s, _) in states.items()},
        "contactable": any(s == "allowed" for s, _ in states.values()),
        "resume_date": r.resume_date.isoformat() if r.resume_date else None,
        "last_interaction_at": r.last_interaction_at.isoformat() if r.last_interaction_at else None,
        "created_at": r.created_at.isoformat(),
    }


async def _docs(session: AsyncSession, records: list[TalentRecord]) -> list[dict[str, Any]]:
    ids = [r.id for r in records]
    states = await cty.current_states(session, ids)
    tags: dict[str, list[str]] = defaultdict(list)
    for tid, tag in (
        await session.execute(
            select(TalentTag.talent_id, TalentTag.tag_id).where(TalentTag.talent_id.in_(ids))
        )
    ).all():
        tags[tid].append(tag)
    pools: dict[str, list[str]] = defaultdict(list)
    for ref, pool in (
        await session.execute(
            select(PoolMembership.talent_ref, PoolMembership.pool_id).where(
                PoolMembership.talent_ref.in_(ids)
            )
        )
    ).all():
        pools[ref].append(pool)
    sources = await sources_for(session, ids)
    return [
        _doc(r, states.get(r.id, {}), tags[r.id], sources.get(r.id, []), pools[r.id])
        for r in records
    ]


@router.get("/talent")
async def talent_page(
    services: ServicesDep,
    _: ServiceDep,
    tenant_id: Annotated[str, Query()],
    batch_id: str | None = None,
    since: datetime | None = None,
    cursor: str | None = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 200,
) -> dict[str, Any]:
    async with scoped(services, tenant_id) as session:
        stmt = select(TalentRecord).where(TalentRecord.merged_into.is_(None))
        if batch_id:
            ids: set[str] = set()
            for c in (
                await session.scalars(select(ImportChunk).where(ImportChunk.batch_id == batch_id))
            ).all():
                ids.update(c.result.get("talent_ids", []))
            stmt = select(TalentRecord).where(
                TalentRecord.merged_into.is_(None), TalentRecord.id.in_(sorted(ids))
            )
        if since:
            stmt = stmt.where(TalentRecord.created_at >= since)
        if cursor:
            ts, rid = decode_time_cursor(cursor)
            stmt = stmt.where(
                or_(
                    TalentRecord.created_at > ts,
                    and_(TalentRecord.created_at == ts, TalentRecord.id > rid),
                )
            )
        rows = list(
            (
                await session.scalars(
                    stmt.order_by(TalentRecord.created_at, TalentRecord.id).limit(limit + 1)
                )
            ).all()
        )
        page = rows[:limit]
        nxt = encode_cursor(page[-1].created_at, page[-1].id) if len(rows) > limit else None
        return {"items": await _docs(session, page), "next_cursor": nxt}


@router.post("/talent/docs")
async def talent_docs(body: DocsIn, services: ServicesDep, _: ServiceDep) -> dict[str, Any]:
    async with scoped(services, body.tenant_id) as session:
        rows = list(
            (
                await session.scalars(
                    select(TalentRecord).where(
                        TalentRecord.id.in_(body.ids), TalentRecord.merged_into.is_(None)
                    )
                )
            ).all()
        )
        found = {r.id for r in rows}
        return {
            "items": await _docs(session, rows),
            "missing": [i for i in body.ids if i not in found],
        }


@router.post("/talent/screen")
async def screen(body: ScreenIn, services: ServicesDep, _: ServiceDep) -> dict[str, Any]:
    async with scoped(services, body.tenant_id) as session:
        records = {
            r.id: r
            for r in (
                await session.scalars(select(TalentRecord).where(TalentRecord.id.in_(body.ids)))
            ).all()
        }
        verdicts = await cty.recompute(
            session, body.tenant_id, [i for i, r in records.items() if r.merged_into is None]
        )
        off = await off_limits_names(session) + body.off_limits_extra
        today = datetime.now(UTC).date()
        locale = await org_locale(session, body.tenant_id)
        out: dict[str, Any] = {}
        for tid in body.ids:
            r = records.get(tid)
            if r is None or r.merged_into:
                out[tid] = {"eligible": False, "reasons": ["not_found"]}
                continue
            reasons: list[str] = []
            v = verdicts.get(tid, {})
            if r.primary_basis == LawfulBasis.UNKNOWN:
                reasons.append("unknown_basis")
            if r.status == RecordStatus.DO_NOT_CONTACT:
                reasons.append("do_not_contact")
            if any(x.reason == "unsubscribed" for x in v.values()):
                reasons.append("unsubscribed")
            if not any(x.state == "allowed" for x in v.values()):
                reasons.append("not_contactable")
            company = matches_off_limits(list(r.companies or []), off)
            if company:
                reasons.append("off_limits")
            out[tid] = {
                "eligible": not reasons,
                "reasons": sorted(set(reasons)),
                "contactability": {ch: str(x.state) for ch, x in v.items()},
                "freshness": freshness_warning(r.resume_date, today, locale)
                or resume_age_label(r.resume_date, locale),
                "stale": freshness_warning(r.resume_date, today) is not None,
                "facts": {
                    "headline": r.headline,
                    "skills": list(r.skills or []),
                    "experience_years": r.experience_years,
                    "industries": list(r.industries or []),
                    "city": r.location,
                    "experiences": [
                        {
                            "title": e.get("title"),
                            "company": e.get("company"),
                            "current": e.get("current"),
                        }
                        for e in (r.experiences or [])
                    ],
                    "first_name": (r.name_for(locale) or "").split()[0]
                    if r.name_for(locale)
                    else None,
                    "resume_year": resume_age_label(r.resume_date, locale),
                    "source_type": r.primary_source,
                    "basis": r.primary_basis,
                },
            }
        return {"items": out}


async def _mission(session: AsyncSession, mission_id: str, tenant_id: str) -> SourcingMission:
    m = await session.scalar(
        select(SourcingMission)
        .where(SourcingMission.id == mission_id, SourcingMission.tenant_id == tenant_id)
        .with_for_update(key_share=True)
    )
    if m is None:
        raise Problem(404, "not-found")
    return m


@router.get("/missions")
async def list_missions(
    services: ServicesDep,
    _: ServiceDep,
    status: Annotated[str, Query()],
    cursor: Annotated[str | None, Query(pattern="^[A-Za-z0-9_-]{1,40}$")] = None,
    recoverable: bool = False,
) -> dict[str, Any]:
    async with tenant_session(services.sessionmaker, None) as session:
        stmt = select(
            SourcingMission.id,
            SourcingMission.tenant_id,
            SourcingMission.status,
            SourcingMission.status_reason,
            SourcingMission.version,
        ).where(SourcingMission.status == status)
        if cursor:
            stmt = stmt.where(SourcingMission.id > cursor)
        if recoverable:
            stmt = stmt.where(ready_for_retry())
        rows = (await session.execute(stmt.order_by(SourcingMission.id).limit(501))).all()
        return {
            "items": [
                {
                    "id": m.id,
                    "tenant_id": m.tenant_id,
                    "status": m.status,
                    "reason": m.status_reason,
                    "version": m.version,
                }
                for m in rows[:500]
            ],
            "next_cursor": rows[499].id if len(rows) > 500 else None,
        }


@router.get("/missions/{mission_id}")
async def get_mission(
    mission_id: str, services: ServicesDep, _: ServiceDep, tenant_id: Annotated[str, Query()]
) -> dict[str, Any]:
    async with scoped(services, tenant_id) as session:
        m = await session.get(SourcingMission, mission_id)
        if m is None or m.tenant_id != tenant_id:
            raise Problem(404, "not-found")
        existing = list(
            (
                await session.scalars(
                    select(ShortlistItem.talent_ref).where(ShortlistItem.mission_id == mission_id)
                )
            ).all()
        )
        return {
            "id": m.id,
            "tenant_id": tenant_id,
            "title": m.title,
            "brief": m.brief,
            "must_have": list(m.must_have or []),
            "nice_to_have": list(m.nice_to_have or []),
            "sources": list(m.sources or []),
            "off_limits": list(m.off_limits or []),
            "target_count": m.target_count,
            "budget": m.budget,
            "status": m.status,
            "status_reason": m.status_reason,
            "version": m.version,
            "brief_preview": m.brief_preview,
            "progress": m.progress,
            "pool_id": m.pool_id,
            "created_by": m.created_by,
            "ai_cost": m.ai_cost,
            "shortlisted_refs": [r for r in existing if r],
            "locale": await org_locale(session, tenant_id),
        }


@router.patch("/missions/{mission_id}")
async def patch_mission(
    mission_id: str, body: MissionPatch, services: ServicesDep, caller: ServiceDep
) -> dict[str, Any]:
    async with scoped(services, body.tenant_id) as session:
        m = await _mission(session, mission_id, body.tenant_id)
        if {"retry_version", "retry_reason"} & body.model_fields_set:
            if caller.client_id != "ahanroba-agent":
                raise Problem(403, "forbidden")
            if body.model_fields_set != {"tenant_id", "retry_reason", "retry_version"}:
                raise Problem(422, "validation-error")
            if (
                m.status != MissionStatus.PAUSED
                or m.version != body.retry_version
                or m.status_reason != body.retry_reason
                or m.updated_at > now() - RETRY_AFTER
            ):
                return {"status": m.status, "stop": True}
            retry = retry_mode(m.status_reason, m.brief_preview)
            if retry == "review":
                return {"status": m.status, "stop": True}
            if retry == "run":
                m.status = str(MissionStatus.RUNNING)
                m.status_reason = None
            m.bump()
            emit(
                session,
                f"ahanroba.mission.{retry}",
                {
                    "mission_id": m.id,
                    "tenant_id": m.tenant_id,
                    "retry_version": m.version,
                },
                tenant_id=m.tenant_id,
                key=m.id,
                topic=Topics.INT_MISSIONS,
            )
            return {
                "status": m.status,
                "stop": False,
                "retry": retry,
                "version": m.version,
            }
        if body.expected_version is not None and m.version != body.expected_version:
            return {"status": m.status, "stop": True}
        if m.status in {
            MissionStatus.BRIEF_PENDING,
            MissionStatus.CANCELLED,
            MissionStatus.COMPLETED,
            MissionStatus.BUDGET_EXHAUSTED,
            MissionStatus.SHORTLIST_READY,
        }:
            return {"status": m.status, "stop": True}
        if m.status == MissionStatus.PAUSED and (
            body.expected_version is None
            or retry_mode(m.status_reason, m.brief_preview) != "plan"
            or body.status not in {MissionStatus.BRIEF_PENDING, MissionStatus.PAUSED}
        ):
            return {"status": m.status, "stop": True}
        if body.status == MissionStatus.RUNNING.value and m.status != MissionStatus.RUNNING:
            return {"status": m.status, "stop": True}
        if body.status is not None:
            if body.status == MissionStatus.BRIEF_PENDING.value and m.status not in {
                MissionStatus.DRAFT,
                MissionStatus.PAUSED,
            }:
                raise Problem(409, "invalid-state", status_now=m.status)
            m.status = body.status
            m.status_reason = body.status_reason
            if body.status == MissionStatus.BRIEF_PENDING.value:
                notify(
                    session,
                    body.tenant_id,
                    [m.created_by],
                    "mission_brief",
                    params={"title": m.title},
                    link=f"/missions/{m.id}",
                )
        for key in ("brief_preview", "progress", "ai_cost", "agent_run_ref"):
            value = getattr(body, key)
            if value is not None:
                setattr(m, key, value)
        m.bump()
        return {"status": m.status, "stop": False}


@router.post("/missions/{mission_id}/shortlist")
async def add_shortlist(
    mission_id: str, body: ShortlistIn, services: ServicesDep, _: ServiceDep
) -> dict[str, Any]:
    async with scoped(services, body.tenant_id) as session:
        m = await _mission(session, mission_id, body.tenant_id)
        if m.status != MissionStatus.RUNNING:
            return {"added": 0, "stop": True}
        existing = set(
            (
                await session.scalars(
                    select(ShortlistItem.talent_ref).where(ShortlistItem.mission_id == mission_id)
                )
            ).all()
        )
        rank = len(existing)
        added = 0
        note = await org_text(session, body.tenant_id, "pool.agent_note")
        for item in body.items:
            ref = str(item["talent_ref"])
            if ref in existing:
                continue
            rank += 1
            session.add(
                ShortlistItem(
                    id=new_id("sli"),
                    tenant_id=body.tenant_id,
                    mission_id=mission_id,
                    talent_ref=ref,
                    source="network" if ref.startswith("network:") else "own",
                    rank=int(item.get("rank") or rank),
                    score=float(item.get("score", 0)),
                    headline=item.get("headline"),
                    reasons=item.get("reasons", []),
                    gaps=item.get("gaps", []),
                    evidence=item.get("evidence", []),
                    contactability=item.get("contactability", {}),
                    freshness=item.get("freshness"),
                    draft_message=item.get("draft_message"),
                )
            )
            if m.pool_id:
                session.add(
                    PoolMembership(
                        tenant_id=body.tenant_id,
                        pool_id=m.pool_id,
                        talent_ref=ref,
                        added_by=m.created_by,
                        source=str(PoolSource.MISSION),
                        note=note,
                    )
                )
            existing.add(ref)
            added += 1
        return {"added": added, "stop": False}


@router.post("/missions/{mission_id}/finalize")
async def finalize_mission(
    mission_id: str, body: MissionFinalizeIn, services: ServicesDep, _: ServiceDep
) -> dict[str, Any]:
    async with scoped(services, body.tenant_id) as session:
        m = await _mission(session, mission_id, body.tenant_id)
        if m.status != MissionStatus.RUNNING:
            return {"status": m.status}
        items = (
            await session.scalars(
                select(ShortlistItem).where(ShortlistItem.mission_id == mission_id)
            )
        ).all()
        own = sum(1 for i in items if i.source == "own")
        approval_id: str | None = None
        try:
            approval = await services.platform.create_approval(
                {
                    "product": "ahanroba",
                    "kind": "shortlist_review",
                    "action_class": "write",
                    "subject_ref": m.id,
                    "title": m.title,
                    "summary": await org_text(
                        session, body.tenant_id, "shortlist.summary", count=len(items)
                    ),
                    "approver_ids": [m.created_by],
                    "requested_by": "ahanroba-agent",
                    "payload": {"items": len(items), "status": body.status},
                },
                org_id=body.tenant_id,
                key=f"shortlist:{m.id}",
            )
            approval_id = str(approval.get("approval_id"))
        except CoreError, CoreUnavailable:
            approval_id = None
        m.status = body.status
        m.status_reason = body.reason
        m.approval_request_id = approval_id
        m.bump()
        emit(
            session,
            "ahanroba.shortlist.ready",
            ShortlistReady(
                mission_id=m.id,
                tenant_id=body.tenant_id,
                items_count=len(items),
                sources=ShortlistSources(own=own, network=len(items) - own),
                status=body.status,
                approval_request_id=approval_id,
            ),
            tenant_id=body.tenant_id,
            key=m.id,
        )
        notify(
            session,
            body.tenant_id,
            [m.created_by],
            "shortlist_ready",
            params={"title": m.title, "count": len(items)},
            link=f"/missions/{m.id}",
        )
        audit(
            session,
            body.tenant_id,
            None,
            "mission.shortlist_ready",
            m.id,
            items=len(items),
            status=body.status,
        )
        return {"status": m.status, "approval_request_id": approval_id}


async def _alert_snapshot(session: AsyncSession, saved: SavedSearch) -> dict[str, Any]:
    restrict_ids = await restricted_talent_ids(
        session, saved.tenant_id, saved.owner_id, saved.filters
    )
    data = {
        "id": saved.id,
        "tenant_id": saved.tenant_id,
        "owner_id": saved.owner_id,
        "name": saved.name,
        "query_text": saved.query_text,
        "filters": saved.filters,
        "scope": saved.scope,
        "alert": saved.alert,
        "last_alert_at": saved.last_alert_at.isoformat() if saved.last_alert_at else None,
        "updated_at": saved.updated_at.isoformat(),
        "restrict_ids": restrict_ids,
    }
    return {**data, "revision": body_hash(json.dumps(data, sort_keys=True).encode())}


@router.get("/saved-searches")
async def saved_searches(
    services: ServicesDep, _: ServiceDep, alert: Annotated[str, Query()]
) -> dict[str, Any]:
    async with tenant_session(services.sessionmaker, None) as session:
        rows = await session.scalars(
            select(SavedSearch).where(SavedSearch.alert == alert, SavedSearch.scope != "network")
        )
        return {"items": [await _alert_snapshot(session, s) for s in rows]}


@router.post("/saved-searches/alerted")
async def alerted(body: AlertRunIn, services: ServicesDep, _: ServiceDep) -> dict[str, Any]:
    async with scoped(services, body.tenant_id) as session:
        s = await session.get(SavedSearch, body.saved_search_id, with_for_update=True)
        if s is None or s.alert not in {"daily", "weekly"} or s.scope == "network":
            return {"ok": False}
        if (await _alert_snapshot(session, s))["revision"] != body.revision:
            return {"ok": False}
        s.last_alert_at = now()
        s.last_alert_count = body.count
        if body.count:
            notify(
                session,
                body.tenant_id,
                [s.owner_id],
                "saved_search_alert",
                params={"count": body.count, "name": s.name},
                link=f"/search?saved={s.id}",
            )
        return {"ok": True}


@router.post("/talent/reindex")
async def reindex(body: DocsIn, services: ServicesDep, _: ServiceDep) -> dict[str, Any]:
    async with scoped(services, body.tenant_id) as session:
        emit_index(session, body.tenant_id, body.ids)
        return {"queued": len(body.ids)}


@router.post("/jobs/{name}")
async def run_job(name: str, services: ServicesDep, _: ServiceDep) -> dict[str, Any]:
    from ahanroba_api.jobs import JOBS
    from ahanroba_api.jobs.runner import execute

    if services.settings.env == "prod":
        raise Problem(404, "not-found")
    schedule = JOBS.get(name)
    if schedule is None:
        raise Problem(404, "not-found")
    result = await execute(services, name, schedule.job, lock_s=600)
    return {"job": name, "result": result}


@router.post("/outbox/flush")
async def flush_outbox(services: ServicesDep, _: ServiceDep) -> dict[str, int]:
    from ahanroba_api.events.outbox import relay_once

    if services.settings.env == "prod":
        raise Problem(404, "not-found")
    total = 0
    while sent := await relay_once(services):
        total += sent
    return {"published": total}
