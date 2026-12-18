from collections import defaultdict
from collections.abc import Iterable, Sequence
from datetime import UTC, date, datetime, timedelta
from typing import Any

from sqlalchemy import (
    ColumnElement,
    Select,
    and_,
    case,
    delete,
    exists,
    false,
    func,
    or_,
    select,
    update,
)
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import with_expression

from ahanroba_api.context import Ctx
from ahanroba_api.domain.enums import (
    LawfulBasis,
    PoolVisibility,
    RecordStatus,
    Role,
    SourceType,
    TaskKind,
    TaskStatus,
    TimelineKind,
)
from ahanroba_api.domain.freshness import quiet_since
from ahanroba_api.domain.records import (
    display_initials,
    freshness_warning,
    matches_off_limits,
    resume_age_label,
)
from ahanroba_api.domain.roles import Action
from ahanroba_api.http import check_if_match, redact_receipts
from ahanroba_api.models import (
    Contactability,
    ContactPoint,
    Note,
    OffLimitsEntry,
    Pool,
    PoolMembership,
    PoolStageChange,
    Provenance,
    Tag,
    TalentRecord,
    TalentTag,
    TalentVersion,
    Task,
    TimelineEvent,
)
from ahanroba_api.schemas.common import TagOut, TalentSummary
from ahanroba_api.schemas.talent import (
    ArchiveBulk,
    BulkIn,
    BulkOut,
    BulkRow,
    ContactIn,
    ContactPointMasked,
    ContactsOut,
    ContactValue,
    EvidenceIn,
    InteractionIn,
    InteractionOut,
    KadrStatusOut,
    NoteIn,
    NoteOut,
    NotePatch,
    PoolBulk,
    PoolRef,
    ProvenanceIn,
    ProvenanceOut,
    ResumeOut,
    StatusChangeOut,
    TagBulk,
    TalentCreate,
    TalentOut,
    TalentPatch,
    TaskBulk,
)
from ahanroba_api.services import contactability as cty
from ahanroba_api.services.core import (
    add_timeline,
    audit,
    emit_index,
    notify,
    now,
    org_text,
    owner_ids,
    require_member,
    require_record_capacity,
    retention_policy,
)
from ahanroba_api.services.text_search import matches
from ahanroba_common.crypto import ContactCipher, contact_hash
from ahanroba_common.errors import Problem
from ahanroba_common.ids import new_id
from ahanroba_common.lexicon import Kind, canonical_city, canonical_skill, label
from ahanroba_common.normalize import (
    mask_email,
    mask_phone,
    name_key,
    normalize_email,
    normalize_fa,
    normalize_phone,
)
from ahanroba_common.pagination import Page, decode_time_cursor, encode_cursor
from ahanroba_common.ratelimit import Limit, enforce, hit

CONTACT_REVEAL_LIMIT = Limit("contacts", 200, 86400)
VIEW_ANOMALY = Limit("record_views", 200, 3600)
PROVENANCE_IN_DETAIL = 20


def normalize_contact(kind: str, raw: str) -> str | None:
    if kind == "email":
        return normalize_email(raw)
    if kind == "phone":
        return normalize_phone(raw)
    return raw.strip() or None


def masked(kind: str, value: str) -> str:
    return mask_email(value) if kind == "email" else mask_phone(value)


def kadr_status_out(record: TalentRecord) -> KadrStatusOut | None:
    if record.kadr_candidate_ref is None:
        return None
    return KadrStatusOut(
        application_id=record.kadr_candidate_ref,
        status=record.kadr_status,
        job_title=record.kadr_job_title,
        changed_at=record.kadr_status_at,
        checked_at=record.kadr_checked_at,
    )


def to_summary(
    record: TalentRecord,
    states: dict[str, tuple[str, str]],
    tags: Sequence[Tag] = (),
    sources: Sequence[str] = (),
    *,
    lang: str = "en",
    restricted: bool = False,
) -> TalentSummary:
    today = datetime.now(UTC).date()
    name = record.name_for(lang)
    return TalentSummary(
        id=record.id,
        display_name=display_initials(name) if restricted else name,
        name_fa=None if restricted else record.name_fa,
        name_en=None if restricted else record.name_en,
        headline=record.headline,
        city=record.location,
        city_label=label(Kind.CITY, record.location, lang) if record.location else None,
        remote_ok=record.remote_ok,
        experience_years=record.experience_years,
        skills=list(record.skills or []),
        status=record.status,
        resume_date=record.resume_date,
        resume_age=resume_age_label(record.resume_date, lang),
        freshness_warning=freshness_warning(record.resume_date, today, lang),
        last_interaction_at=record.last_interaction_at,
        contactability={ch: s for ch, (s, _) in states.items()},
        contactability_reasons={ch: r for ch, (_, r) in states.items()},
        sources=sorted(set(sources)) or [record.primary_source],
        primary_basis=record.primary_basis,
        tags=[TagOut.model_validate(t) for t in tags],
        owner_id=record.owner_id,
        created_at=record.created_at,
    )


async def tags_for(session: AsyncSession, ids: Iterable[str]) -> dict[str, list[Tag]]:
    out: dict[str, list[Tag]] = defaultdict(list)
    id_list = list(set(ids))
    if not id_list:
        return out
    rows = await session.execute(
        select(TalentTag.talent_id, Tag)
        .join(Tag, Tag.id == TalentTag.tag_id)
        .where(TalentTag.talent_id.in_(id_list))
    )
    for tid, tag in rows.all():
        out[tid].append(tag)
    return out


async def sources_for(session: AsyncSession, ids: Iterable[str]) -> dict[str, list[str]]:
    out: dict[str, list[str]] = defaultdict(list)
    id_list = list(set(ids))
    if not id_list:
        return out
    for tid, src in (
        await session.execute(
            select(Provenance.talent_id, Provenance.source_type).where(
                Provenance.talent_id.in_(id_list)
            )
        )
    ).all():
        out[tid].append(src)
    return out


async def summaries(ctx: Ctx, records: Sequence[TalentRecord]) -> list[TalentSummary]:
    ids = [r.id for r in records]
    states = await cty.current_states(ctx.session, ids)
    tags = await tags_for(ctx.session, ids)
    sources = await sources_for(ctx.session, ids)
    restricted = not ctx.can(Action.VIEW_RECORDS)
    return [
        to_summary(
            r,
            states.get(r.id, {}),
            tags.get(r.id, []),
            sources.get(r.id, []),
            lang=ctx.lang,
            restricted=restricted,
        )
        for r in records
    ]


def visible_pool(ctx: Ctx) -> ColumnElement[bool]:
    if ctx.can(Action.VIEW_RECORDS):
        return or_(Pool.visibility == PoolVisibility.TEAM, Pool.owner_id == ctx.user_id)
    if not ctx.can(Action.VIEW_SHARED_POOLS):
        return false()
    return (Pool.visibility == PoolVisibility.TEAM) & Pool.shared_with_hiring_managers.is_(True)


def visible_people(ctx: Ctx) -> Select[str]:
    return (
        select(PoolMembership.talent_ref)
        .join(Pool, Pool.id == PoolMembership.pool_id)
        .where(visible_pool(ctx))
    )


async def load(ctx: Ctx, talent_id: str, *, for_update: bool = False) -> TalentRecord:
    stmt = select(TalentRecord).where(TalentRecord.id == talent_id)
    if for_update:
        stmt = stmt.with_for_update(key_share=True)
    record = await ctx.session.scalar(stmt)
    if record is None or (record.merged_into is not None and not for_update):
        if record is not None and record.merged_into and ctx.can(Action.VIEW_RECORDS):
            raise Problem(
                404,
                "not-found",
                detail=f"merged into {record.merged_into}",
                merged_into=record.merged_into,
            )
        raise Problem(404, "not-found")
    if not ctx.can(Action.VIEW_RECORDS):
        member = await ctx.session.scalar(
            select(visible_people(ctx).where(PoolMembership.talent_ref == talent_id).exists())
        )
        if not member:
            raise Problem(404, "not-found")
    return record


async def off_limits_names(session: AsyncSession) -> list[str]:
    current = now()
    rows = await session.scalars(
        select(OffLimitsEntry.company_name).where(
            or_(OffLimitsEntry.until.is_(None), OffLimitsEntry.until > current)
        )
    )
    return list(rows.all())


async def detail(ctx: Ctx, talent_id: str) -> TalentOut:
    record = await load(ctx, talent_id)
    await _view_anomaly(ctx)
    summary = (await summaries(ctx, [record]))[0]
    restricted = not ctx.can(Action.VIEW_RECORDS)
    contacts = (
        []
        if restricted
        else [
            ContactPointMasked.model_validate(c)
            for c in (
                await ctx.session.scalars(
                    select(ContactPoint).where(ContactPoint.talent_id == talent_id)
                )
            ).all()
        ]
    )
    prov = (
        await ctx.session.scalars(
            select(Provenance)
            .where(Provenance.talent_id == talent_id)
            .order_by(Provenance.created_at.desc(), Provenance.id.desc())
            .limit(PROVENANCE_IN_DETAIL)
        )
    ).all()
    prov_total = len(prov)
    if prov_total == PROVENANCE_IN_DETAIL:
        prov_total = (
            await ctx.session.scalar(
                select(func.count())
                .select_from(Provenance)
                .where(Provenance.talent_id == talent_id)
            )
        ) or 0
    detail_rows = (
        await ctx.session.scalars(
            select(Contactability)
            .where(Contactability.talent_id == talent_id)
            .execution_options(populate_existing=True)
        )
    ).all()
    pools = (
        await ctx.session.execute(
            select(Pool.id, Pool.name)
            .join(PoolMembership, PoolMembership.pool_id == Pool.id)
            .where(
                PoolMembership.talent_ref == talent_id,
                visible_pool(ctx),
            )
        )
    ).all()
    off = matches_off_limits(list(record.companies or []), await off_limits_names(ctx.session))
    audit(ctx.session, ctx.org_id, ctx.user_id, "talent.viewed", talent_id)
    return TalentOut(
        **summary.model_dump(),
        summary=record.summary,
        industries=list(record.industries or []),
        companies=list(record.companies or []),
        experiences=list(record.experiences or []),
        education=list(record.education or []),
        links=[] if restricted else list(record.links or []),
        resume_version=record.resume_version,
        has_resume_file=bool(record.resume_file_key) and not restricted,
        contact_points=contacts,
        provenance=[ProvenanceOut.model_validate(p) for p in prov],
        provenance_total=prov_total,
        contactability_detail=[
            {
                "channel": c.channel,
                "state": c.state,
                "reason": c.reason,
                "computed_at": c.computed_at,
            }
            for c in detail_rows
        ],
        pools=[PoolRef(id=i, name=n) for i, n in pools],
        kadr=kadr_status_out(record),
        snooze_until=record.snooze_until,
        retention_until=record.retention_until,
        merged_into=record.merged_into,
        resana_profile_ref=record.resana_profile_ref,
        off_limits_company=off,
        version=record.version,
    )


async def _view_anomaly(ctx: Ctx) -> None:
    state = await hit(ctx.services.redis, VIEW_ANOMALY, f"{ctx.org_id}:{ctx.user_id}")
    if state.remaining == -1:
        notify(
            ctx.session,
            ctx.org_id,
            await owner_ids(ctx.services, ctx.org_id),
            "view_anomaly",
            params={"user": ctx.user_id},
        )
        audit(ctx.session, ctx.org_id, ctx.user_id, "anomaly.mass_view")


async def list_records(
    ctx: Ctx,
    *,
    limit: int,
    cursor: str | None,
    status: str | None,
    q: str | None,
    tag_id: str | None,
    source: str | None,
    contactable: str | None,
    batch_id: str | None,
    activity: str | None = None,
) -> Page[TalentSummary]:
    stmt = select(TalentRecord).where(TalentRecord.merged_into.is_(None))
    restricted = not ctx.can(Action.VIEW_RECORDS)
    if restricted:
        stmt = stmt.where(TalentRecord.id.in_(visible_people(ctx)))
    if status:
        stmt = stmt.where(TalentRecord.status == status)
    else:
        stmt = stmt.where(TalentRecord.status != RecordStatus.ARCHIVED)
    if q:
        stmt = stmt.where(
            matches(
                q,
                *(() if restricted else (TalentRecord.name_fa, TalentRecord.name_en)),
                TalentRecord.headline,
                TalentRecord.location,
                func.array_to_string(TalentRecord.skills, " "),
            )
        )
    if tag_id:
        stmt = stmt.where(
            exists().where(TalentTag.talent_id == TalentRecord.id, TalentTag.tag_id == tag_id)
        )
    if source:
        stmt = stmt.where(
            exists().where(
                Provenance.talent_id == TalentRecord.id, Provenance.source_type == source
            )
        )
    if batch_id:
        stmt = stmt.where(TalentRecord.created_by_batch == batch_id)
    if contactable:
        stmt = stmt.where(
            exists().where(
                Contactability.talent_id == TalentRecord.id, Contactability.state == contactable
            )
        )
    if activity:
        edge = quiet_since(now())
        stmt = stmt.where(
            or_(TalentRecord.last_interaction_at.is_(None), TalentRecord.last_interaction_at < edge)
            if activity == "quiet"
            else TalentRecord.last_interaction_at >= edge
        )
    total = await ctx.session.scalar(select(func.count()).select_from(stmt.subquery()))
    if cursor:
        ts, rid = decode_time_cursor(cursor)
        stmt = stmt.where(
            or_(
                TalentRecord.created_at < ts,
                and_(TalentRecord.created_at == ts, TalentRecord.id < rid),
            )
        )
    rows = (
        await ctx.session.scalars(
            stmt.order_by(TalentRecord.created_at.desc(), TalentRecord.id.desc()).limit(limit + 1)
        )
    ).all()
    nxt = (
        encode_cursor(rows[limit - 1].created_at, rows[limit - 1].id) if len(rows) > limit else None
    )
    return Page(items=await summaries(ctx, rows[:limit]), next_cursor=nxt, total=int(total or 0))


async def attach_contacts(
    session: AsyncSession,
    cipher: ContactCipher,
    hash_key: bytes,
    tenant_id: str,
    talent_id: str,
    contacts: Iterable[ContactIn | dict[str, str]],
    provenance_id: str | None,
) -> list[tuple[str, str]]:
    conflicts: list[tuple[str, str]] = []
    for c in contacts:
        kind = c.type if isinstance(c, ContactIn) else c["type"]
        raw = c.value if isinstance(c, ContactIn) else c["value"]
        value = normalize_contact(kind, raw)
        if value is None:
            continue
        digest = contact_hash(hash_key, kind, value)
        existing = await session.scalar(
            select(ContactPoint).where(ContactPoint.type == kind, ContactPoint.value_hash == digest)
        )
        if existing is not None:
            if existing.talent_id != talent_id:
                conflicts.append((kind, existing.talent_id))
            continue
        session.add(
            ContactPoint(
                id=new_id("cp"),
                tenant_id=tenant_id,
                talent_id=talent_id,
                type=kind,
                value_encrypted=cipher.encrypt(tenant_id, value),
                value_hash=digest,
                masked=masked(kind, value),
                provenance_id=provenance_id,
            )
        )
    await session.flush()
    return conflicts


def _clean_skills(skills: Iterable[str]) -> list[str]:
    return sorted({canonical_skill(s) for s in skills if s and s.strip()})


async def create_manual(ctx: Ctx, body: TalentCreate) -> TalentOut:
    ctx.require(Action.EDIT_RECORDS)
    prov_in: ProvenanceIn = body.provenance
    tid = new_id("tal")
    current = now()
    collected = prov_in.collected_at or current
    policy = await retention_policy(ctx.session, ctx.org_id)
    await require_record_capacity(ctx.services, ctx.session, ctx.org_id)
    record = TalentRecord(
        id=tid,
        tenant_id=ctx.org_id,
        name_fa=normalize_fa(body.name_fa) if body.name_fa else None,
        name_en=body.name_en.strip() if body.name_en else None,
        name_key=name_key(body.name_fa or body.name_en or ""),
        headline=body.headline,
        location=canonical_city(body.city) if body.city else None,
        remote_ok=body.remote_ok,
        experience_years=body.experience_years,
        skills=_clean_skills(body.skills),
        primary_source=str(prov_in.source_type),
        primary_basis=str(prov_in.lawful_basis),
        owner_id=ctx.user_id,
        last_interaction_at=collected,
        retention_until=policy.retention_until(collected),
    )
    ctx.session.add(record)
    prov = Provenance(
        id=new_id("prv"),
        tenant_id=ctx.org_id,
        talent_id=tid,
        source_type=str(prov_in.source_type),
        collected_at=collected,
        lawful_basis=str(prov_in.lawful_basis),
        notice_given=prov_in.notice_given,
        evidence_ref=prov_in.evidence_ref,
        description=prov_in.description,
        fields=["*"],
        created_by=ctx.user_id,
    )
    ctx.session.add(prov)
    await ctx.session.flush()
    conflicts = await attach_contacts(
        ctx.session,
        ctx.services.cipher,
        ctx.services.hash_key,
        ctx.org_id,
        tid,
        body.contacts,
        prov.id,
    )
    if conflicts:
        raise Problem(
            409,
            "conflict",
            detail="A record with this contact already exists",
            existing_talent_id=conflicts[0][1],
        )
    await add_timeline(
        ctx.session,
        ctx.org_id,
        tid,
        TimelineKind.IMPORTED,
        summary=await org_text(ctx.session, ctx.org_id, "timeline.created_manually"),
        actor_id=ctx.user_id,
        meta={"source": str(prov_in.source_type)},
    )
    await cty.recompute(ctx.session, ctx.org_id, [tid])
    if prov_in.lawful_basis == LawfulBasis.UNKNOWN:
        ctx.session.add(
            Task(
                id=new_id("task"),
                tenant_id=ctx.org_id,
                talent_id=tid,
                assignee_id=ctx.user_id,
                kind=TaskKind.REVIEW_UNKNOWN,
                title=await org_text(ctx.session, ctx.org_id, "task.review_unknown"),
            )
        )
    emit_index(ctx.session, ctx.org_id, [tid])
    audit(ctx.session, ctx.org_id, ctx.user_id, "talent.created", tid)
    await ctx.session.flush()
    return await detail(ctx, tid)


async def add_provenance(ctx: Ctx, talent_id: str, body: EvidenceIn) -> TalentOut:
    ctx.require(Action.COMPLIANCE_WRITE)
    record = await load(ctx, talent_id, for_update=True)
    current = now()
    evidence_id = new_id("prv")
    unknown = (
        await ctx.session.scalars(
            select(Provenance).where(
                Provenance.talent_id == talent_id,
                Provenance.lawful_basis == LawfulBasis.UNKNOWN,
                Provenance.superseded_by.is_(None),
            )
        )
    ).all()
    for row in unknown:
        row.superseded_by = evidence_id
    ctx.session.add(
        Provenance(
            id=evidence_id,
            tenant_id=ctx.org_id,
            talent_id=talent_id,
            source_type=str(body.source_type),
            collected_at=body.collected_at or current,
            lawful_basis=str(body.lawful_basis),
            notice_given=body.notice_given,
            evidence_ref=body.evidence_ref,
            description=body.description,
            fields=["lawful_basis"],
            created_by=ctx.user_id,
        )
    )
    if record.primary_basis == LawfulBasis.UNKNOWN:
        record.primary_basis = str(body.lawful_basis)
    record.bump()
    open_reviews = (
        await ctx.session.scalars(
            select(Task).where(
                Task.talent_id == talent_id,
                Task.kind == TaskKind.REVIEW_UNKNOWN,
                Task.status == TaskStatus.OPEN,
            )
        )
    ).all()
    for task in open_reviews:
        task.status = str(TaskStatus.DONE)
    await add_timeline(
        ctx.session,
        ctx.org_id,
        talent_id,
        TimelineKind.UPDATED,
        summary=await org_text(ctx.session, ctx.org_id, "timeline.basis_evidence_added"),
        actor_id=ctx.user_id,
        meta={"lawful_basis": str(body.lawful_basis), "evidence_ref": body.evidence_ref},
    )
    await ctx.session.flush()
    await cty.recompute(ctx.session, ctx.org_id, [talent_id])
    emit_index(ctx.session, ctx.org_id, [talent_id])
    audit(ctx.session, ctx.org_id, ctx.user_id, "talent.provenance_added", talent_id)
    await ctx.session.flush()
    return await detail(ctx, talent_id)


async def patch(ctx: Ctx, talent_id: str, body: TalentPatch, if_match: str) -> TalentOut:
    ctx.require(Action.EDIT_RECORDS)
    record = await load(ctx, talent_id, for_update=True)
    check_if_match(if_match, record.version)
    data = body.model_dump(exclude_unset=True)
    if data.get("owner_id") is not None:
        await require_member(ctx.services, ctx.org_id, data["owner_id"])
    if "skills" in data and data["skills"] is not None:
        data["skills"] = _clean_skills(data["skills"])
    if "city" in data:
        data["location"] = canonical_city(data.pop("city") or "") if data.get("city") else None
    for key, value in data.items():
        setattr(record, key, value)
    if {"name_fa", "name_en"} & data.keys():
        record.name_key = name_key(record.name_fa or record.name_en or "")
    record.field_provenance = {
        **(record.field_provenance or {}),
        **{k: f"manual:{ctx.user_id}" for k in data},
    }
    record.bump()
    await add_timeline(
        ctx.session,
        ctx.org_id,
        talent_id,
        TimelineKind.UPDATED,
        summary=await org_text(ctx.session, ctx.org_id, "timeline.record_edited"),
        actor_id=ctx.user_id,
        meta={"fields": sorted(data)},
    )
    emit_index(ctx.session, ctx.org_id, [talent_id])
    await ctx.session.flush()
    return await detail(ctx, talent_id)


async def delete_record(ctx: Ctx, talent_id: str) -> None:
    ctx.require(Action.DELETE_RECORDS)
    record = await load(ctx, talent_id, for_update=True)
    await purge(ctx.session, ctx.org_id, [record.id])
    audit(ctx.session, ctx.org_id, ctx.user_id, "talent.deleted", talent_id)


async def purge(session: AsyncSession, tenant_id: str, talent_ids: Sequence[str]) -> int:
    if not talent_ids:
        return 0
    await redact_receipts(session, tenant_id)
    await session.execute(delete(PoolMembership).where(PoolMembership.talent_ref.in_(talent_ids)))
    await session.execute(delete(PoolStageChange).where(PoolStageChange.talent_ref.in_(talent_ids)))
    result = await session.execute(delete(TalentRecord).where(TalentRecord.id.in_(talent_ids)))
    emit_index(session, tenant_id, talent_ids, "delete")
    return int(getattr(result, "rowcount", 0) or 0)


async def provenance_page(
    ctx: Ctx, talent_id: str, limit: int, cursor: str | None
) -> Page[Provenance]:
    await load(ctx, talent_id)
    stmt = select(Provenance).where(Provenance.talent_id == talent_id)
    if cursor:
        ts, rid = decode_time_cursor(cursor)
        stmt = stmt.where(
            or_(Provenance.created_at < ts, and_(Provenance.created_at == ts, Provenance.id < rid))
        )
    rows = (
        await ctx.session.scalars(
            stmt.order_by(Provenance.created_at.desc(), Provenance.id.desc()).limit(limit + 1)
        )
    ).all()
    nxt = (
        encode_cursor(rows[limit - 1].created_at, rows[limit - 1].id) if len(rows) > limit else None
    )
    return Page(items=list(rows[:limit]), next_cursor=nxt)


def visible_timeline(ctx: Ctx, talent_id: str) -> Select[TimelineEvent]:
    """Filter before paging. A note preview always reflects its current, permitted text."""
    linked_note = and_(TimelineEvent.kind == TimelineKind.NOTE, TimelineEvent.ref.is_not(None))
    allowed = or_(Note.visibility == "team", Note.author_id == ctx.user_id)
    visible = select(Pool.id).where(visible_pool(ctx))
    pool_event = TimelineEvent.kind.in_((TimelineKind.POOL_ADDED, TimelineKind.POOL_STAGE))
    excerpt = case((linked_note, func.left(Note.body, 200)), else_=TimelineEvent.summary)
    return (
        select(TimelineEvent)
        .outerjoin(
            Note,
            and_(
                linked_note,
                Note.id == TimelineEvent.ref,
                Note.talent_id == TimelineEvent.talent_id,
                Note.tenant_id == TimelineEvent.tenant_id,
                allowed,
            ),
        )
        .where(
            TimelineEvent.talent_id == talent_id,
            or_(~linked_note, Note.id.is_not(None)),
            or_(~pool_event, TimelineEvent.ref.in_(visible)),
        )
        .options(with_expression(TimelineEvent.summary, excerpt))
        .execution_options(populate_existing=True)
    )


async def timeline(ctx: Ctx, talent_id: str, limit: int, cursor: str | None) -> Page[TimelineEvent]:
    await load(ctx, talent_id)
    stmt = visible_timeline(ctx, talent_id)
    if cursor:
        ts, rid = decode_time_cursor(cursor)
        stmt = stmt.where(
            or_(TimelineEvent.at < ts, and_(TimelineEvent.at == ts, TimelineEvent.id < rid))
        )
    rows = (
        await ctx.session.scalars(
            stmt.order_by(TimelineEvent.at.desc(), TimelineEvent.id.desc()).limit(limit + 1)
        )
    ).all()
    nxt = encode_cursor(rows[limit - 1].at, rows[limit - 1].id) if len(rows) > limit else None
    return Page(items=list(rows[:limit]), next_cursor=nxt)


async def reveal_contacts(ctx: Ctx, talent_id: str) -> ContactsOut:
    ctx.require(Action.VIEW_CONTACTS)
    if "ahanroba.contacts:read" not in ctx.principal.scopes:
        raise Problem(403, "insufficient-scope", required_scope="ahanroba.contacts:read")
    await load(ctx, talent_id)
    state = await enforce(ctx.services.redis, CONTACT_REVEAL_LIMIT, f"{ctx.org_id}:{ctx.user_id}")
    points = (
        await ctx.session.scalars(select(ContactPoint).where(ContactPoint.talent_id == talent_id))
    ).all()
    audit(ctx.session, ctx.org_id, ctx.user_id, "contacts.revealed", talent_id, count=len(points))
    return ContactsOut(
        items=[
            ContactValue(
                id=p.id,
                type=p.type,
                value=ctx.services.cipher.decrypt(ctx.org_id, p.value_encrypted),
                verified=p.verified,
                bounced=p.bounced,
            )
            for p in points
        ],
        remaining_today=max(state.remaining, 0),
    )


async def resume(ctx: Ctx, talent_id: str, fmt: str) -> ResumeOut:
    ctx.require(Action.VIEW_RECORDS)
    record = await load(ctx, talent_id)
    await enforce(ctx.services.redis, CONTACT_REVEAL_LIMIT, f"{ctx.org_id}:{ctx.user_id}")
    audit(ctx.session, ctx.org_id, ctx.user_id, "resume.downloaded", talent_id, format=fmt)
    if fmt == "text" or not record.resume_file_key:
        return ResumeOut(
            format="text",
            text=record.resume_text or record.summary or "",
            resume_date=record.resume_date,
            resume_version=record.resume_version,
        )
    url = ctx.services.storage.presign_get(record.resume_file_key, expires=900)
    return ResumeOut(
        format="url", url=url, resume_date=record.resume_date, resume_version=record.resume_version
    )


async def add_note(ctx: Ctx, talent_id: str, body: NoteIn) -> NoteOut:
    ctx.require(Action.EDIT_RECORDS)
    await load(ctx, talent_id)
    note = Note(
        id=new_id("note"),
        tenant_id=ctx.org_id,
        talent_id=talent_id,
        author_id=ctx.user_id,
        body=body.body,
        visibility=body.visibility,
    )
    ctx.session.add(note)
    await add_timeline(
        ctx.session,
        ctx.org_id,
        talent_id,
        TimelineKind.NOTE,
        ref=note.id,
        actor_id=ctx.user_id,
    )
    await ctx.session.flush()
    await ctx.session.refresh(note)
    return NoteOut.model_validate(note)


async def list_notes(ctx: Ctx, talent_id: str) -> list[NoteOut]:
    await load(ctx, talent_id)
    rows = await ctx.session.scalars(
        select(Note)
        .where(
            Note.talent_id == talent_id,
            or_(Note.visibility == "team", Note.author_id == ctx.user_id),
        )
        .order_by(Note.created_at.desc())
    )
    return [NoteOut.model_validate(n) for n in rows.all()]


async def _own_note(ctx: Ctx, note_id: str) -> Note:
    ctx.require(Action.EDIT_RECORDS)
    note = await ctx.session.get(Note, note_id, with_for_update=True)
    if note is None or (note.visibility != "team" and note.author_id != ctx.user_id):
        raise Problem(404, "not-found")
    if note.author_id != ctx.user_id and ctx.role not in {Role.OWNER, Role.ADMIN}:
        raise Problem(403, "forbidden")
    return note


async def _remove_note_preview(ctx: Ctx, note: Note) -> None:
    """Old events stored an excerpt. Current previews are derived at read time."""
    await ctx.session.execute(
        update(TimelineEvent)
        .where(
            TimelineEvent.talent_id == note.talent_id,
            TimelineEvent.kind == TimelineKind.NOTE,
            TimelineEvent.ref == note.id,
        )
        .values(summary=None)
    )


async def patch_note(ctx: Ctx, note_id: str, body: NotePatch) -> NoteOut:
    note = await _own_note(ctx, note_id)
    note.body = body.body
    note.updated_at = now()
    await _remove_note_preview(ctx, note)
    await ctx.session.flush()
    return NoteOut.model_validate(note)


async def delete_note(ctx: Ctx, note_id: str) -> None:
    note = await _own_note(ctx, note_id)
    await _remove_note_preview(ctx, note)
    await ctx.session.delete(note)


async def log_interaction(ctx: Ctx, talent_id: str, body: InteractionIn) -> InteractionOut:
    ctx.require(Action.EDIT_RECORDS)
    await load(ctx, talent_id)
    kind = {"call": TimelineKind.CALL, "meeting": TimelineKind.MEETING, "note": TimelineKind.NOTE}[
        body.kind
    ]
    policy = await retention_policy(ctx.session, ctx.org_id)
    occurred = min(
        body.occurred_at if body.occurred_at.tzinfo else body.occurred_at.replace(tzinfo=UTC), now()
    )
    event = await add_timeline(
        ctx.session,
        ctx.org_id,
        talent_id,
        kind,
        summary=body.summary,
        actor_id=ctx.user_id,
        at=occurred,
        retention=policy,
    )
    task_id = None
    if body.next_task:
        task = Task(
            id=new_id("task"),
            tenant_id=ctx.org_id,
            talent_id=talent_id,
            assignee_id=ctx.user_id,
            kind=str(body.next_task.kind),
            title=body.next_task.title or await org_text(ctx.session, ctx.org_id, "task.follow_up"),
            due_at=body.next_task.due_at,
            created_by=ctx.user_id,
            source_ref=event.id,
        )
        ctx.session.add(task)
        task_id = task.id
    await ctx.session.flush()
    record = await ctx.session.get(TalentRecord, talent_id)
    await cty.recompute(ctx.session, ctx.org_id, [talent_id])
    return InteractionOut(
        timeline_event_id=event.id,
        task_id=task_id,
        last_interaction_at=record.last_interaction_at if record else None,
    )


async def set_status(ctx: Ctx, talent_id: str, status: RecordStatus) -> StatusChangeOut:
    ctx.require(Action.EDIT_RECORDS)
    record = await load(ctx, talent_id, for_update=True)
    record.status = str(status)
    record.bump()
    kind = TimelineKind.ARCHIVED if status == RecordStatus.ARCHIVED else TimelineKind.DO_NOT_CONTACT
    await add_timeline(ctx.session, ctx.org_id, talent_id, kind, actor_id=ctx.user_id)
    verdicts = await cty.recompute(ctx.session, ctx.org_id, [talent_id])
    if status == RecordStatus.DO_NOT_CONTACT:
        from ahanroba_api.campaigns.lifecycle import stop_active_enrollments

        await stop_active_enrollments(
            ctx.services, ctx.session, ctx.org_id, [talent_id], "do_not_contact"
        )
    emit_index(ctx.session, ctx.org_id, [talent_id])
    audit(ctx.session, ctx.org_id, ctx.user_id, f"talent.{status}", talent_id)
    return StatusChangeOut(
        id=talent_id,
        status=record.status,
        contactability={ch: str(v.state) for ch, v in verdicts.get(talent_id, {}).items()},
    )


async def bulk(ctx: Ctx, request: BulkIn) -> BulkOut:
    ctx.require(Action.EDIT_RECORDS)
    body = request.root
    existing = set(
        (
            await ctx.session.scalars(
                select(TalentRecord.id).where(
                    TalentRecord.id.in_(body.talent_ids), TalentRecord.merged_into.is_(None)
                )
            )
        ).all()
    )
    results: list[BulkRow] = []
    ok_ids: list[str] = []
    for tid in body.talent_ids:
        if tid not in existing:
            results.append(BulkRow(talent_id=tid, ok=False, error="not_found"))
        else:
            ok_ids.append(tid)
    if isinstance(body, TagBulk):
        if await ctx.session.get(Tag, body.tag_id) is None:
            raise Problem(404, "not-found", detail="tag not found")
        if body.action == "tag":
            present = set(
                (
                    await ctx.session.scalars(
                        select(TalentTag.talent_id).where(
                            TalentTag.tag_id == body.tag_id, TalentTag.talent_id.in_(ok_ids)
                        )
                    )
                ).all()
            )
            for tid in ok_ids:
                if tid not in present:
                    ctx.session.add(
                        TalentTag(
                            tenant_id=ctx.org_id,
                            talent_id=tid,
                            tag_id=body.tag_id,
                            added_by=ctx.user_id,
                        )
                    )
        else:
            await ctx.session.execute(
                delete(TalentTag).where(
                    TalentTag.tag_id == body.tag_id, TalentTag.talent_id.in_(ok_ids)
                )
            )
        emit_index(ctx.session, ctx.org_id, ok_ids)
    elif isinstance(body, PoolBulk):
        from ahanroba_api.services import pools

        if body.action == "add_to_pool":
            added = await pools.add_members(ctx, body.pool_id, ok_ids, None)
            skipped = {s["ref"]: s["reason"] for s in added.skipped}
            results.extend(
                BulkRow(talent_id=t, ok=t not in skipped, error=skipped.get(t)) for t in ok_ids
            )
            ok_ids = []
        else:
            await pools.remove_members(ctx, body.pool_id, ok_ids)
    elif isinstance(body, ArchiveBulk):
        await ctx.session.execute(
            update(TalentRecord)
            .where(TalentRecord.id.in_(ok_ids))
            .values(status=str(RecordStatus.ARCHIVED))
        )
        await cty.recompute(ctx.session, ctx.org_id, ok_ids)
        emit_index(ctx.session, ctx.org_id, ok_ids)
    elif isinstance(body, TaskBulk):
        default_title = await org_text(ctx.session, ctx.org_id, "task.follow_up")
        for tid in ok_ids:
            ctx.session.add(
                Task(
                    id=new_id("task"),
                    tenant_id=ctx.org_id,
                    talent_id=tid,
                    assignee_id=ctx.user_id,
                    kind=str(body.task.kind),
                    title=body.task.title or default_title,
                    due_at=body.task.due_at,
                    created_by=ctx.user_id,
                )
            )
    else:
        from ahanroba_api.campaigns.service import add_to_draft

        await add_to_draft(ctx, body.campaign_id, ok_ids)
    results.extend(BulkRow(talent_id=t, ok=True) for t in ok_ids)
    audit(
        ctx.session,
        ctx.org_id,
        ctx.user_id,
        f"bulk.{body.action}",
        None,
        count=len(body.talent_ids),
    )
    await ctx.session.flush()
    order = {t: i for i, t in enumerate(body.talent_ids)}
    results.sort(key=lambda r: order.get(r.talent_id, 0))
    return BulkOut(
        action=body.action,
        succeeded=sum(r.ok for r in results),
        failed=sum(not r.ok for r in results),
        results=results,
    )


def snapshot(record: TalentRecord) -> dict[str, Any]:
    return {
        "name_fa": record.name_fa,
        "name_en": record.name_en,
        "headline": record.headline,
        "location": record.location,
        "remote_ok": record.remote_ok,
        "experience_years": record.experience_years,
        "skills": list(record.skills or []),
        "industries": list(record.industries or []),
        "companies": list(record.companies or []),
        "experiences": list(record.experiences or []),
        "education": list(record.education or []),
        "summary": record.summary,
        "resume_date": record.resume_date.isoformat() if record.resume_date else None,
        "resume_file_key": record.resume_file_key,
        "status": record.status,
        "resume_version": record.resume_version,
    }


async def save_version(session: AsyncSession, record: TalentRecord, batch_id: str | None) -> None:
    session.add(
        TalentVersion(
            tenant_id=record.tenant_id,
            talent_id=record.id,
            resume_version=record.resume_version,
            resume_date=record.resume_date,
            snapshot=snapshot(record),
            batch_id=batch_id,
        )
    )


def apply_fields(record: TalentRecord, fields: dict[str, Any], *, source: str) -> list[str]:
    changed: list[str] = []
    mapping = {
        "name_fa": fields.get("name_fa"),
        "name_en": fields.get("name_en"),
        "headline": fields.get("headline"),
        "location": fields.get("city"),
        "remote_ok": fields.get("remote_ok"),
        "experience_years": fields.get("experience_years"),
        "summary": fields.get("summary"),
        "resume_text": fields.get("resume_text"),
        "resume_file_key": fields.get("resume_file_key"),
    }
    for key, value in mapping.items():
        if value not in (None, "", []):
            setattr(record, key, value)
            changed.append(key)
    for key in ("skills", "industries", "companies"):
        incoming = fields.get(key) or []
        if incoming:
            setattr(record, key, sorted(set(getattr(record, key) or []) | set(incoming)))
            changed.append(key)
    if fields.get("experiences"):
        record.experiences = list(fields["experiences"])
        changed.append("experiences")
    if fields.get("education"):
        record.education = list(fields["education"])
    if fields.get("links"):
        record.links = sorted(set(record.links or []) | set(fields["links"]))
    if fields.get("resume_date"):
        record.resume_date = date.fromisoformat(str(fields["resume_date"]))
    record.name_key = name_key(record.name_fa or record.name_en or "")
    record.field_provenance = {**(record.field_provenance or {}), **dict.fromkeys(changed, source)}
    if fields.get("confidence"):
        record.field_confidence = {**(record.field_confidence or {}), **fields["confidence"]}
    return changed


async def ingest_record(
    session: AsyncSession,
    *,
    cipher: ContactCipher,
    hash_key: bytes,
    tenant_id: str,
    batch_id: str,
    owner_id: str,
    item: dict[str, Any],
    basis: dict[str, Any],
    retention_months: int,
    allow_create: bool,
) -> tuple[str, str]:
    fields = item.get("fields", {})
    contacts = item.get("contacts", [])
    source = str(item.get("source_type") or basis.get("source_type") or SourceType.CV_UPLOAD)
    lawful = str(basis.get("lawful_basis") or LawfulBasis.UNKNOWN)
    collected_raw = (
        fields.get("resume_date") or basis.get("collected_to") or basis.get("collected_from")
    )
    collected = (
        datetime.combine(date.fromisoformat(str(collected_raw)), datetime.min.time(), UTC)
        if collected_raw
        else now()
    )
    target_id: str | None = None
    for c in contacts:
        value = normalize_contact(c["type"], c["value"])
        if value is None:
            continue
        hit_id = await session.scalar(
            select(ContactPoint.talent_id).where(
                ContactPoint.type == c["type"],
                ContactPoint.value_hash == contact_hash(hash_key, c["type"], value),
            )
        )
        if hit_id:
            target_id = hit_id
            break
    if target_id is None and item.get("merge_into"):
        candidate = await session.get(TalentRecord, item["merge_into"])
        target_id = (
            candidate.id if candidate is not None and candidate.merged_into is None else None
        )
    record: TalentRecord | None = None
    if target_id is not None:
        record = await session.get(TalentRecord, target_id)
        if record is not None and record.merged_into:
            record = await session.get(TalentRecord, record.merged_into)
    retention_days = round(retention_months * 30.44)
    if record is None:
        if not allow_create:
            raise Problem(
                402, "quota-exceeded", detail="The workspace has reached its record limit."
            )
        record = TalentRecord(
            id=new_id("tal"),
            tenant_id=tenant_id,
            primary_source=source,
            primary_basis=lawful,
            owner_id=owner_id,
            created_by_batch=batch_id,
            last_interaction_at=collected,
            retention_until=collected + timedelta(days=retention_days),
            skills=[],
            industries=[],
            companies=[],
            experiences=[],
            education=[],
            links=[],
            field_provenance={},
            field_confidence={},
        )
        apply_fields(record, fields, source=f"{source}:{batch_id}")
        session.add(record)
        outcome = "created"
    else:
        incoming_date = (
            date.fromisoformat(str(fields["resume_date"])) if fields.get("resume_date") else None
        )
        newer = incoming_date is not None and (
            record.resume_date is None or incoming_date > record.resume_date
        )
        if newer:
            await save_version(session, record, batch_id)
            apply_fields(record, fields, source=f"{source}:{batch_id}")
            record.resume_version += 1
        else:
            for key in ("skills", "industries", "companies"):
                setattr(
                    record,
                    key,
                    sorted(set(getattr(record, key) or []) | set(fields.get(key) or [])),
                )
        if record.last_interaction_at is None or collected > record.last_interaction_at:
            record.last_interaction_at = collected
            record.retention_until = collected + timedelta(days=retention_days)
        record.bump()
        outcome = "merged"
    await session.flush()
    prov = Provenance(
        id=new_id("prv"),
        tenant_id=tenant_id,
        talent_id=record.id,
        source_type=source,
        batch_id=batch_id,
        collected_at=collected,
        lawful_basis=lawful,
        notice_given=False,
        evidence_ref=item.get("row_ref"),
        description=str(basis.get("source_description") or "")[:500] or None,
        fields=sorted(k for k, v in fields.items() if v not in (None, "", [])),
    )
    session.add(prov)
    await session.flush()
    await attach_contacts(session, cipher, hash_key, tenant_id, record.id, contacts, prov.id)
    await add_timeline(
        session,
        tenant_id,
        record.id,
        TimelineKind.IMPORTED,
        summary=await org_text(
            session,
            tenant_id,
            "timeline.imported" if outcome == "created" else "timeline.merged_with_newer_cv",
        ),
        ref=batch_id,
        meta={"outcome": outcome, "row_ref": item.get("row_ref")},
    )
    return record.id, outcome
