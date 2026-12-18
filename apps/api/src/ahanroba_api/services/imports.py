import math
from datetime import timedelta
from typing import Any

from sqlalchemy import func, select

from ahanroba_api.context import Ctx
from ahanroba_api.db import one_at_a_time
from ahanroba_api.domain import files
from ahanroba_api.domain.enums import ImportStatus, LawfulBasis
from ahanroba_api.domain.roles import Action
from ahanroba_api.models import ImportBatch, ImportFile, TalentRecord, TimelineEvent
from ahanroba_api.schemas.work import (
    CompleteIn,
    ErrorsOut,
    FileSpec,
    ImportCreate,
    ImportCreated,
    ImportFileOut,
    ImportOut,
    MappingIn,
    UploadInstruction,
    UploadPlan,
)
from ahanroba_api.services import talent as talent_svc
from ahanroba_api.services.core import audit, emit, entitlement, now
from ahanroba_common.errors import Problem
from ahanroba_common.events import Topics
from ahanroba_common.ids import new_id
from ahanroba_common.pagination import Page, decode_time_cursor, encode_cursor
from ahanroba_common.sensitive import detect_sensitive_column

REVERT_WINDOW = timedelta(days=7)
MAX_CONCURRENT = 5
TARGET_FIELDS = frozenset(
    {
        "full_name",
        "first_name",
        "last_name",
        "email",
        "phone",
        "headline",
        "city",
        "experience_years",
        "skills",
        "current_company",
        "industry",
        "resume_date",
        "linkedin_url",
        "notes",
        "remote_ok",
        "do_not_import",
    }
)


def file_kind(name: str) -> str:
    lower = name.lower()
    if lower.endswith(files.ARCHIVES):
        return "zip"
    if lower.endswith(files.SPREADSHEETS):
        return "spreadsheet"
    if lower.endswith(files.STRUCTURED):
        return "ats_json"
    if lower.endswith(files.DOCUMENTS):
        return "document"
    raise Problem(422, "validation-error", detail=f"unsupported file type: {name}")


def _out(batch: ImportBatch, files: list[ImportFile]) -> ImportOut:
    return ImportOut(
        id=batch.id,
        name=batch.name,
        status=batch.status,
        source_type=batch.source_type,
        declared_basis=batch.declared_basis,
        attestation=batch.attestation,
        stats=batch.stats or {},
        progress=batch.progress or {},
        mapping=batch.mapping,
        mapping_proposal=batch.mapping_proposal,
        preview_rows=batch.preview_rows,
        dropped_columns=list(batch.dropped_columns or []),
        error_summary=batch.error_summary or [],
        files=[ImportFileOut.model_validate(f) for f in files],
        created_by=batch.created_by,
        created_at=batch.created_at,
        committed_at=batch.committed_at,
        revert_until=batch.committed_at + REVERT_WINDOW if batch.committed_at else None,
        version=batch.version,
    )


async def _files(ctx: Ctx, batch_id: str) -> list[ImportFile]:
    return list(
        (
            await ctx.session.scalars(
                select(ImportFile)
                .where(ImportFile.batch_id == batch_id)
                .order_by(ImportFile.created_at)
            )
        ).all()
    )


async def load(ctx: Ctx, batch_id: str, *, for_update: bool = False) -> ImportBatch:
    stmt = select(ImportBatch).where(ImportBatch.id == batch_id)
    if for_update:
        stmt = stmt.with_for_update(key_share=True)
    batch = await ctx.session.scalar(stmt)
    if batch is None:
        raise Problem(404, "not-found")
    return batch


async def get(ctx: Ctx, batch_id: str) -> ImportOut:
    ctx.require(Action.IMPORT)
    batch = await load(ctx, batch_id)
    return _out(batch, await _files(ctx, batch_id))


async def list_batches(
    ctx: Ctx, status: str | None, limit: int, cursor: str | None
) -> Page[ImportOut]:
    ctx.require(Action.IMPORT)
    stmt = select(ImportBatch)
    if status:
        stmt = stmt.where(ImportBatch.status == status)
    if cursor:
        ts, rid = decode_time_cursor(cursor)
        stmt = stmt.where(
            (ImportBatch.created_at < ts)
            | ((ImportBatch.created_at == ts) & (ImportBatch.id < rid))
        )
    rows = (
        await ctx.session.scalars(
            stmt.order_by(ImportBatch.created_at.desc(), ImportBatch.id.desc()).limit(limit + 1)
        )
    ).all()
    items = [_out(b, await _files(ctx, b.id)) for b in rows[:limit]]
    nxt = (
        encode_cursor(rows[limit - 1].created_at, rows[limit - 1].id) if len(rows) > limit else None
    )
    return Page(items=items, next_cursor=nxt)


def _part_size(ctx: Ctx) -> int:
    return ctx.services.settings.upload_part_size_mb * 1024 * 1024


async def _instruction(ctx: Ctx, f: ImportFile) -> UploadInstruction:
    part = _part_size(ctx)
    storage = ctx.services.storage
    if f.status == "uploaded":
        return UploadInstruction(file_id=f.id, name=f.filename, method="done", part_size=part)
    storage.require_public()
    if f.part_count <= 1:
        return UploadInstruction(
            file_id=f.id,
            name=f.filename,
            method="put",
            url=storage.presign_put(f.s3_key, f.content_type),
            part_size=part,
        )
    if f.upload_id is None:
        f.upload_id = await storage.start_multipart(f.s3_key, f.content_type)
    done = [p["part_number"] for p in await storage.uploaded_parts(f.s3_key, f.upload_id)]
    urls = [storage.presign_part(f.s3_key, f.upload_id, n) for n in range(1, f.part_count + 1)]
    return UploadInstruction(
        file_id=f.id,
        name=f.filename,
        method="multipart",
        upload_id=f.upload_id,
        part_urls=urls,
        uploaded_parts=done,
        part_size=part,
    )


async def _add_files(ctx: Ctx, batch: ImportBatch, specs: list[FileSpec]) -> None:
    await one_at_a_time(ctx.session, f"ahanroba-import:{ctx.org_id}:{batch.id}")
    per_batch = await entitlement(
        ctx.services, ctx.org_id, "ahanroba:import_files_per_batch", 10000
    )
    count = (
        await ctx.session.scalar(
            select(func.count()).select_from(ImportFile).where(ImportFile.batch_id == batch.id)
        )
        or 0
    )
    if count + len(specs) > per_batch:
        raise Problem(402, "quota-exceeded", detail=f"At most {per_batch} files per batch")
    known = set(
        (
            await ctx.session.scalars(
                select(ImportFile.file_sha256).where(ImportFile.batch_id == batch.id)
            )
        ).all()
    )
    part = _part_size(ctx)
    for spec in specs:
        if spec.sha256 in known:
            continue
        kind = file_kind(spec.name)
        if kind == "document" and spec.size > 10 * 1024 * 1024:
            raise Problem(422, "validation-error", detail=f"{spec.name}: a CV can be at most 10 MB")
        fid = new_id("imf")
        ctx.session.add(
            ImportFile(
                id=fid,
                tenant_id=ctx.org_id,
                batch_id=batch.id,
                filename=spec.name,
                kind=kind,
                size=spec.size,
                content_type=spec.content_type,
                file_sha256=spec.sha256,
                s3_key=f"tenants/{ctx.org_id}/imports/{batch.id}/raw/{fid}-{spec.sha256[:12]}",
                part_count=max(1, math.ceil(spec.size / part)),
            )
        )
        known.add(spec.sha256)
    await ctx.session.flush()


async def create(ctx: Ctx, body: ImportCreate) -> ImportCreated:
    ctx.require(Action.IMPORT)
    if body.files:
        ctx.services.storage.require_public()
    active = await ctx.session.scalar(
        select(func.count())
        .select_from(ImportBatch)
        .where(
            ImportBatch.status.in_(
                [
                    ImportStatus.UPLOADING,
                    ImportStatus.MAPPING,
                    ImportStatus.PROCESSING,
                    ImportStatus.COMMITTING,
                ]
            )
        )
    )
    if (active or 0) >= MAX_CONCURRENT:
        raise Problem(
            429, "rate-limited", detail=f"At most {MAX_CONCURRENT} concurrent import batches"
        )
    current = now()
    batch = ImportBatch(
        id=new_id("imp"),
        tenant_id=ctx.org_id,
        created_by=ctx.user_id,
        name=body.name,
        status=str(ImportStatus.UPLOADING),
        source_type=str(body.declared_basis.source_type),
        declared_basis=body.declared_basis.model_dump(mode="json"),
        attestation={
            "not_purchased_or_scraped": True,
            "by": ctx.user_id,
            "at": current.isoformat(),
        },
        stats={},
        progress={},
        dropped_columns=[],
        error_summary=[],
    )
    ctx.session.add(batch)
    await ctx.session.flush()
    await _add_files(ctx, batch, body.files)
    audit(
        ctx.session,
        ctx.org_id,
        ctx.user_id,
        "import.created",
        batch.id,
        declared_basis=batch.declared_basis,
        attestation=True,
    )
    files = await _files(ctx, batch.id)
    plan = UploadPlan(
        part_size_mb=ctx.services.settings.upload_part_size_mb,
        urls_endpoint=f"/v1/imports/{batch.id}/files",
        expires_at=current + timedelta(hours=2),
        files=[await _instruction(ctx, f) for f in files],
    )
    await ctx.session.refresh(batch)
    return ImportCreated(**_out(batch, files).model_dump(), upload=plan)


async def more_files(ctx: Ctx, batch_id: str, specs: list[FileSpec]) -> UploadPlan:
    ctx.require(Action.IMPORT)
    batch = await load(ctx, batch_id, for_update=True)
    if batch.status != ImportStatus.UPLOADING:
        raise Problem(409, "invalid-state", detail="uploads are closed for this batch")
    if specs:
        await _add_files(ctx, batch, specs)
    files = await _files(ctx, batch_id)
    return UploadPlan(
        part_size_mb=ctx.services.settings.upload_part_size_mb,
        urls_endpoint=f"/v1/imports/{batch.id}/files",
        expires_at=now() + timedelta(hours=2),
        files=[await _instruction(ctx, f) for f in files if f.status != "uploaded"],
    )


async def complete_file(ctx: Ctx, batch_id: str, file_id: str, body: CompleteIn) -> ImportOut:
    ctx.require(Action.IMPORT)
    batch = await load(ctx, batch_id, for_update=True)
    f = await ctx.session.get(ImportFile, file_id)
    if f is None or f.batch_id != batch_id:
        raise Problem(404, "not-found")
    if f.status != "uploaded":
        if f.upload_id and f.part_count > 1:
            parts = [
                p.model_dump() for p in body.parts
            ] or await ctx.services.storage.uploaded_parts(f.s3_key, f.upload_id)
            if len(parts) < f.part_count:
                raise Problem(
                    409,
                    "invalid-state",
                    detail="some parts are still missing",
                    missing=f.part_count - len(parts),
                )
            await ctx.services.storage.complete_multipart(f.s3_key, f.upload_id, parts)
        elif not await ctx.services.storage.exists(f.s3_key):
            raise Problem(409, "invalid-state", detail="the file has not been uploaded yet")
        f.status = "uploaded"
    await ctx.session.flush()
    files = await _files(ctx, batch_id)
    if all(x.status == "uploaded" for x in files) and batch.status == ImportStatus.UPLOADING:
        batch.status = str(ImportStatus.PROCESSING)
        batch.progress = {"stage": "analyzing", "files_total": len(files), "files_done": 0}
        batch.bump()
        emit(
            ctx.session,
            "ahanroba.import.analyze",
            {"batch_id": batch.id, "tenant_id": ctx.org_id},
            tenant_id=ctx.org_id,
            key=batch.id,
            topic=Topics.INT_IMPORTS,
        )
    return _out(batch, files)


async def set_mapping(ctx: Ctx, batch_id: str, body: MappingIn) -> ImportOut:
    ctx.require(Action.IMPORT)
    batch = await load(ctx, batch_id, for_update=True)
    if batch.status != ImportStatus.MAPPING:
        raise Problem(
            409, "import-not-committable", detail="the batch is not waiting for a column mapping"
        )
    headers = list((batch.mapping_proposal or {}).get("mapping", {}).keys()) or list(body.mapping)
    mapping: dict[str, str] = {}
    dropped: list[str] = []
    for header in headers:
        target = body.mapping.get(header, "do_not_import")
        if target not in TARGET_FIELDS:
            raise Problem(
                422,
                "validation-error",
                detail=f"unknown target field {target!r} for column {header!r}",
            )
        if detect_sensitive_column(header):
            if target != "do_not_import":
                raise Problem(
                    422,
                    "sensitive-filter-rejected",
                    detail=f"column {header!r} holds a sensitive attribute and is never imported",
                    rejected=[header],
                )
            dropped.append(header)
        mapping[header] = target
    batch.mapping = mapping
    batch.dropped_columns = sorted(
        set(dropped)
        | {h for h, t in mapping.items() if t == "do_not_import" and detect_sensitive_column(h)}
    )
    batch.status = str(ImportStatus.PROCESSING)
    batch.progress = {**(batch.progress or {}), "stage": "processing"}
    batch.bump()
    audit(
        ctx.session,
        ctx.org_id,
        ctx.user_id,
        "import.mapping_confirmed",
        batch_id,
        dropped=batch.dropped_columns,
    )
    emit(
        ctx.session,
        "ahanroba.import.process",
        {"batch_id": batch.id, "tenant_id": ctx.org_id},
        tenant_id=ctx.org_id,
        key=batch.id,
        topic=Topics.INT_IMPORTS,
    )
    return _out(batch, await _files(ctx, batch_id))


async def commit(ctx: Ctx, batch_id: str) -> ImportOut:
    ctx.require(Action.IMPORT)
    batch = await load(ctx, batch_id, for_update=True)
    basis = batch.declared_basis or {}
    if not basis.get("lawful_basis") or not (batch.attestation or {}).get(
        "not_purchased_or_scraped"
    ):
        raise Problem(422, "missing-provenance")
    if batch.status != ImportStatus.READY_TO_COMMIT:
        raise Problem(409, "import-not-committable", status_now=batch.status)
    batch.status = str(ImportStatus.COMMITTING)
    batch.progress = {**(batch.progress or {}), "stage": "committing", "chunks_done": 0}
    batch.bump()
    emit(
        ctx.session,
        "ahanroba.import.commit",
        {"batch_id": batch.id, "tenant_id": ctx.org_id},
        tenant_id=ctx.org_id,
        key=batch.id,
        topic=Topics.INT_IMPORTS,
    )
    audit(ctx.session, ctx.org_id, ctx.user_id, "import.commit_requested", batch_id)
    return _out(batch, await _files(ctx, batch_id))


async def cancel(ctx: Ctx, batch_id: str) -> ImportOut:
    ctx.require(Action.IMPORT)
    batch = await load(ctx, batch_id, for_update=True)
    if batch.status in {
        ImportStatus.COMMITTING,
        ImportStatus.COMMITTED,
        ImportStatus.REVERTED,
        ImportStatus.CANCELLED,
    }:
        raise Problem(409, "invalid-state", detail="only uncommitted batches can be cancelled")
    batch.status = str(ImportStatus.CANCELLED)
    batch.cancelled_at = now()
    batch.bump()
    deleted = await ctx.services.storage.delete_prefix(f"tenants/{ctx.org_id}/imports/{batch.id}/")
    emit(
        ctx.session,
        "ahanroba.import.cancel",
        {"batch_id": batch.id, "tenant_id": ctx.org_id},
        tenant_id=ctx.org_id,
        key=batch.id,
        topic=Topics.INT_IMPORTS,
    )
    audit(
        ctx.session, ctx.org_id, ctx.user_id, "import.cancelled", batch_id, objects_deleted=deleted
    )
    return _out(batch, await _files(ctx, batch_id))


async def revert(ctx: Ctx, batch_id: str) -> dict[str, Any]:
    ctx.require(Action.IMPORT_REVERT)
    batch = await load(ctx, batch_id, for_update=True)
    if batch.status != ImportStatus.COMMITTED or batch.committed_at is None:
        raise Problem(409, "invalid-state", detail="only committed batches can be reverted")
    if now() - batch.committed_at > REVERT_WINDOW:
        raise Problem(410, "revert-window-closed")
    created = list(
        (
            await ctx.session.scalars(
                select(TalentRecord.id).where(TalentRecord.created_by_batch == batch_id)
            )
        ).all()
    )
    touched = set(
        (
            await ctx.session.scalars(
                select(TimelineEvent.talent_id).where(
                    TimelineEvent.talent_id.in_(created),
                    TimelineEvent.kind.notin_(["imported", "updated", "pool_added"]),
                )
            )
        ).all()
    )
    removable = [t for t in created if t not in touched]
    deleted = await talent_svc.purge(ctx.session, ctx.org_id, removable)
    batch.status = str(ImportStatus.REVERTED)
    batch.reverted_at = now()
    batch.stats = {
        **(batch.stats or {}),
        "reverted": deleted,
        "kept_with_interactions": len(touched),
    }
    batch.bump()
    audit(
        ctx.session,
        ctx.org_id,
        ctx.user_id,
        "import.reverted",
        batch_id,
        deleted=deleted,
        kept=len(touched),
    )
    return {"batch_id": batch_id, "deleted": deleted, "kept_with_interactions": len(touched)}


async def errors(ctx: Ctx, batch_id: str) -> ErrorsOut:
    ctx.require(Action.IMPORT)
    batch = await load(ctx, batch_id)
    url = (
        ctx.services.storage.presign_get(
            batch.errors_file_key, expires=3600, filename=f"{batch_id}-errors.csv"
        )
        if batch.errors_file_key
        else None
    )
    return ErrorsOut(url=url, count=int((batch.stats or {}).get("failed", 0)))


def unknown_basis(batch: ImportBatch) -> bool:
    return (batch.declared_basis or {}).get("lawful_basis") == LawfulBasis.UNKNOWN
