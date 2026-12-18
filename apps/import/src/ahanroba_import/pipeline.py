import asyncio
import csv
import hashlib
import io
import json
from collections import Counter
from dataclasses import dataclass, field
from typing import Any

import structlog

from ahanroba_common.internal import ApiRejected
from ahanroba_common.metrics import IMPORT_DOCUMENTS
from ahanroba_common.platform import CoreError
from ahanroba_import import mapping as mapper
from ahanroba_import import records
from ahanroba_import.container import Services
from ahanroba_import.records import Candidate
from ahanroba_import.sources import (
    ARCHIVE,
    DOCUMENT,
    SPREADSHEET,
    STRUCTURED,
    Document,
    SourceError,
    Table,
    expand_zip,
    read_table,
    suffix,
)

log = structlog.get_logger()
PROGRESS_EVERY = 25


@dataclass
class Report:
    errors: list[dict[str, str]] = field(default_factory=list)
    counts: Counter[str] = field(default_factory=Counter)

    def fail(self, ref: str, reason: str) -> None:
        self.errors.append({"row_ref": ref, "reason": reason})
        self.counts[reason] += 1

    def summary(self) -> list[dict[str, Any]]:
        return [{"reason": r, "count": n} for r, n in self.counts.most_common(10)]


def _work(tenant_id: str, batch_id: str, name: str) -> str:
    return f"tenants/{tenant_id}/imports/{batch_id}/work/{name}"


class Pipeline:
    def __init__(self, services: Services) -> None:
        self.s = services

    async def _batch(self, tenant_id: str, batch_id: str) -> dict[str, Any]:
        return await self.s.api.call(
            "GET", f"/internal/v1/imports/{batch_id}", params={"tenant_id": tenant_id}
        )

    async def _patch(self, tenant_id: str, batch_id: str, **values: Any) -> None:
        await self.s.api.call(
            "PATCH", f"/internal/v1/imports/{batch_id}", json={"tenant_id": tenant_id, **values}
        )

    async def _scan(self, name: str, content: bytes) -> str:
        try:
            return await self.s.platform.scan_file(name, content)
        except CoreError:
            return "error"

    async def analyze(self, tenant_id: str, batch_id: str) -> None:
        batch = await self._batch(tenant_id, batch_id)
        if batch["status"] != "processing":
            log.info("analyze_skipped", batch_id=batch_id, status=batch["status"])
            return
        tables: list[Table] = []
        file_status: dict[str, str] = {}
        report = Report()
        for f in batch["files"]:
            ext = suffix(f["filename"])
            if ext not in (*SPREADSHEET, *STRUCTURED):
                continue
            content = await self.s.storage.get(f["s3_key"])
            verdict = await self._scan(f["filename"], content)
            if verdict != "clean":
                file_status[f["id"]] = "infected" if verdict == "infected" else "failed"
                report.fail(f["filename"], "infected" if verdict == "infected" else "scan_failed")
                continue
            try:
                tables.append(read_table(f["filename"], content, self.s.settings.max_rows))
            except SourceError as exc:
                file_status[f["id"]] = "failed"
                report.fail(f["filename"], exc.code)
        if not tables:
            await self._patch(
                tenant_id,
                batch_id,
                file_status=file_status or None,
                progress={"stage": "processing", "files_total": len(batch["files"])},
            )
            await self.process(tenant_id, batch_id, prior=report)
            return
        headers: list[str] = []
        for table in tables:
            headers.extend(h for h in table.headers if h not in headers)
        proposal = await mapper.propose(self.s.platform, tenant_id, headers, tables[0].rows)
        await self._patch(
            tenant_id,
            batch_id,
            status="mapping",
            mapping_proposal=proposal,
            preview_rows=mapper.preview(
                tables[0].headers, tables[0].rows, proposal["sensitive_columns"]
            ),
            dropped_columns=proposal["sensitive_columns"],
            file_status=file_status or None,
            stats={"rows_total": sum(len(t.rows) for t in tables)},
            progress={"stage": "mapping", "files_total": len(batch["files"])},
            error_summary=report.summary() or None,
        )

    async def _documents(
        self, batch: dict[str, Any], report: Report, file_status: dict[str, str]
    ) -> list[Document]:
        docs: list[Document] = []
        settings = self.s.settings
        for f in batch["files"]:
            ext = suffix(f["filename"])
            if ext not in (*DOCUMENT, *ARCHIVE):
                continue
            content = await self.s.storage.get(f["s3_key"])
            if ext not in ARCHIVE:
                verdict = await self._scan(f["filename"], content)
                if verdict != "clean":
                    file_status[f["id"]] = "infected" if verdict == "infected" else "failed"
                    reason = "infected" if verdict == "infected" else "scan_failed"
                    report.fail(f["filename"], reason)
                    continue
            if ext in ARCHIVE:
                try:
                    for doc in expand_zip(
                        f["filename"],
                        content,
                        max_entries=settings.max_archive_entries,
                        max_total=settings.max_archive_bytes,
                        max_entry=settings.max_entry_bytes,
                    ):
                        if doc.content:
                            docs.append(doc)
                        else:
                            report.fail(doc.name, "file_too_large")
                except SourceError as exc:
                    file_status[f["id"]] = "failed"
                    report.fail(f["filename"], exc.code)
            else:
                docs.append(Document(f["filename"], content))
        return docs

    async def _parse_cv(
        self, tenant_id: str, batch_id: str, doc: Document, source_type: str, report: Report
    ) -> Candidate | None:
        verdict = await self._scan(doc.name, doc.content)
        if verdict != "clean":
            IMPORT_DOCUMENTS.labels("rejected").inc()
            report.fail(doc.name, "infected" if verdict == "infected" else "scan_failed")
            return None
        try:
            parsed = await self.s.platform.parse_document(doc.name.rsplit("/", 1)[-1], doc.content)
        except CoreError:
            IMPORT_DOCUMENTS.labels("failed").inc()
            report.fail(doc.name, "parse_failed")
            return None
        if parsed.get("status") != "completed":
            IMPORT_DOCUMENTS.labels("failed").inc()
            report.fail(doc.name, str(parsed.get("error") or "parse_failed"))
            return None
        IMPORT_DOCUMENTS.labels("parsed").inc()
        digest = hashlib.sha256(doc.content).hexdigest()[:32]
        key = f"tenants/{tenant_id}/resumes/{batch_id}/{digest}{suffix(doc.name)}"
        await self.s.storage.put(key, doc.content)
        return records.from_cv(doc.name, parsed, key, source_type)

    async def process(self, tenant_id: str, batch_id: str, prior: Report | None = None) -> None:
        batch = await self._batch(tenant_id, batch_id)
        if batch["status"] != "processing":
            log.info("process_skipped", batch_id=batch_id, status=batch["status"])
            return
        report = prior or Report()
        file_status: dict[str, str] = {}
        source_type = str(batch.get("source_type") or "cv_upload")
        candidates: list[Candidate] = []
        mapping = {h: t for h, t in (batch.get("mapping") or {}).items()}
        rows_total = 0
        for f in batch["files"]:
            if suffix(f["filename"]) not in (*SPREADSHEET, *STRUCTURED) or not mapping:
                continue
            try:
                table = read_table(
                    f["filename"], await self.s.storage.get(f["s3_key"]), self.s.settings.max_rows
                )
            except SourceError as exc:
                report.fail(f["filename"], exc.code)
                continue
            for i, row in enumerate(table.rows, start=2):
                rows_total += 1
                candidates.append(
                    records.from_row(table.headers, row, mapping, f"{table.name}#{i}", source_type)
                )
        docs = await self._documents(batch, report, file_status)
        total = rows_total + len(docs)
        await self._patch(
            tenant_id,
            batch_id,
            progress={"stage": "processing", "items_total": total, "items_done": rows_total},
        )
        semaphore = asyncio.Semaphore(self.s.settings.parse_concurrency)
        done = rows_total

        async def parse_one(doc: Document) -> Candidate | None:
            async with semaphore:
                return await self._parse_cv(tenant_id, batch_id, doc, source_type, report)

        for start in range(0, len(docs), PROGRESS_EVERY):
            chunk = docs[start : start + PROGRESS_EVERY]
            parsed = await asyncio.gather(*(parse_one(d) for d in chunk))
            candidates.extend(c for c in parsed if c is not None)
            done += len(chunk)
            await self._patch(
                tenant_id,
                batch_id,
                progress={"stage": "processing", "items_total": total, "items_done": done},
            )
        valid: list[Candidate] = []
        for cand in candidates:
            if cand.identity_ok():
                valid.append(cand)
            else:
                report.fail(cand.row_ref, "no_identity")
        unique, duplicates = records.dedupe(valid, self.s.hash_key)
        hashes = sorted({h for c in unique for h in c.hashes(self.s.hash_key)})
        matched = await self.s.api.call(
            "POST",
            f"/internal/v1/imports/{batch_id}/match-keys",
            json={"tenant_id": tenant_id, "contacts": [{"hash": h} for h in hashes]},
        )
        existing = set(matched.get("contacts", {}))
        will_merge = sum(1 for c in unique if set(c.hashes(self.s.hash_key)) & existing)
        lines = "\n".join(json.dumps(c.payload(), ensure_ascii=False) for c in unique)
        await self.s.storage.put(
            _work(tenant_id, batch_id, "normalized.jsonl"), lines.encode(), "application/x-ndjson"
        )
        errors_key = None
        if report.errors:
            buf = io.StringIO()
            writer = csv.writer(buf)
            writer.writerow(["row_ref", "reason"])
            writer.writerows([e["row_ref"], e["reason"]] for e in report.errors)
            errors_key = _work(tenant_id, batch_id, "errors.csv")
            await self.s.storage.put(errors_key, ("﻿" + buf.getvalue()).encode(), "text/csv")
        warnings = Counter(w for c in unique for w in c.warnings)
        stats = {
            "rows_total": rows_total,
            "files_parsed": len(docs)
            - sum(
                1
                for e in report.errors
                if e["reason"] in {"parse_failed", "empty", "unsupported", "encrypted"}
            ),
            "valid": len(unique),
            "invalid": len(report.errors),
            "duplicates_in_batch": duplicates,
            "will_create": len(unique) - will_merge,
            "will_merge": will_merge,
            "sensitive_columns_dropped": len(batch.get("dropped_columns") or []),
            "sensitive_lines_removed": warnings.get("sensitive_lines_removed", 0),
            "invalid_contacts": warnings.get("invalid_email", 0) + warnings.get("invalid_phone", 0),
        }
        await self._patch(
            tenant_id,
            batch_id,
            status="ready_to_commit" if unique else "failed",
            stats=stats,
            error_summary=report.summary(),
            errors_file_key=errors_key,
            file_status=file_status or None,
            progress={
                "stage": "ready" if unique else "failed",
                "items_total": total,
                "items_done": total,
            },
        )
        log.info(
            "batch_processed", batch_id=batch_id, valid=len(unique), invalid=len(report.errors)
        )

    async def commit(self, tenant_id: str, batch_id: str) -> None:
        batch = await self._batch(tenant_id, batch_id)
        if batch["status"] != "committing":
            log.info("commit_skipped", batch_id=batch_id, status=batch["status"])
            return
        raw = await self.s.storage.get(_work(tenant_id, batch_id, "normalized.jsonl"))
        items = [json.loads(line) for line in raw.decode().splitlines() if line.strip()]
        size = self.s.settings.chunk_size
        chunks = [items[i : i + size] for i in range(0, len(items), size)]
        await self._patch(
            tenant_id,
            batch_id,
            progress={"stage": "committing", "chunks_total": len(chunks), "chunks_done": 0},
        )
        failed = 0
        for no, chunk in enumerate(chunks, start=1):
            result = await self.s.api.call(
                "POST",
                f"/internal/v1/imports/{batch_id}/chunks/{no}",
                json={"tenant_id": tenant_id, "records": chunk},
            )
            failed += int(result.get("failed", 0))
        await self.s.api.call(
            "POST",
            f"/internal/v1/imports/{batch_id}/finalize",
            json={"tenant_id": tenant_id, "stats": {"commit_failed": failed}},
        )
        log.info("batch_committed", batch_id=batch_id, chunks=len(chunks))

    async def handle(self, event_type: str, tenant_id: str, batch_id: str) -> None:
        try:
            if event_type == "ahanroba.import.analyze":
                await self.analyze(tenant_id, batch_id)
            elif event_type == "ahanroba.import.process":
                await self.process(tenant_id, batch_id)
            elif event_type == "ahanroba.import.commit":
                await self.commit(tenant_id, batch_id)
            elif event_type == "ahanroba.import.cancel":
                log.info("batch_cancelled", batch_id=batch_id)
        except ApiRejected as exc:
            log.warning("import_rejected", batch_id=batch_id, status=exc.status, type=event_type)
            if exc.status not in {404, 409}:
                await self._fail(tenant_id, batch_id, "rejected")
        except (SourceError, KeyError, ValueError) as exc:
            log.exception("import_failed", batch_id=batch_id, type=event_type)
            await self._fail(tenant_id, batch_id, type(exc).__name__)

    async def _fail(self, tenant_id: str, batch_id: str, reason: str) -> None:
        try:
            await self._patch(
                tenant_id,
                batch_id,
                status="failed",
                error_summary=[{"reason": reason, "count": 1}],
                progress={"stage": "failed"},
            )
        except ApiRejected:
            log.warning("fail_patch_rejected", batch_id=batch_id)
