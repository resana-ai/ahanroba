from collections.abc import Sequence
from typing import Any

import structlog

from ahanroba_common.events import CloudEvent
from ahanroba_common.platform import CoreError, CoreUnavailable
from ahanroba_common.spare import shared
from ahanroba_search.analyzer import vector_text
from ahanroba_search.container import Services

log = structlog.get_logger()
EMBED_BATCH = 64
PAGE = 200


async def _vectors(services: Services, docs: Sequence[dict[str, Any]]) -> list[list[float] | None]:
    out: list[list[float] | None] = []
    for start in range(0, len(docs), EMBED_BATCH):
        chunk = docs[start : start + EMBED_BATCH]
        try:
            out.extend(await services.platform.embeddings([vector_text(d) for d in chunk]))
        except CoreError, CoreUnavailable:
            log.warning("embeddings_unavailable", count=len(chunk))
            out.extend([None] * len(chunk))
    return out


async def upsert_docs(services: Services, tenant_id: str, docs: Sequence[dict[str, Any]]) -> int:
    if not docs:
        return 0
    # An embedding worker can spend minutes loading its first model. Publish the
    # searchable text first while retaining ordering and retries for this event.
    await services.index.put_documents(tenant_id, docs)
    vectors = await _vectors(services, docs)
    await services.index.put_vectors(tenant_id, docs, vectors)
    return len(docs)


async def index_ids(services: Services, tenant_id: str, ids: Sequence[str]) -> dict[str, int]:
    indexed = deleted = 0
    for start in range(0, len(ids), PAGE):
        chunk = list(ids[start : start + PAGE])
        body = await services.api.call(
            "POST", "/internal/v1/talent/docs", json={"tenant_id": tenant_id, "ids": chunk}
        )
        indexed += await upsert_docs(services, tenant_id, body.get("items", []))
        missing = list(body.get("missing", []))
        if missing:
            await services.index.delete(tenant_id, missing)
            deleted += len(missing)
    return {"indexed": indexed, "deleted": deleted}


async def index_pages(services: Services, tenant_id: str, batch_id: str | None = None) -> int:
    cursor: str | None = None
    total = 0
    while True:
        params: dict[str, Any] = {"tenant_id": tenant_id, "limit": PAGE}
        if batch_id:
            params["batch_id"] = batch_id
        if cursor:
            params["cursor"] = cursor
        body = await services.api.call("GET", "/internal/v1/talent", params=params)
        total += await upsert_docs(services, tenant_id, body.get("items", []))
        cursor = body.get("next_cursor")
        if not cursor:
            return total


async def rebuild(services: Services, tenant_id: str) -> int:
    await services.index.delete_tenant(tenant_id)
    return await index_pages(services, tenant_id)


async def handle(services: Services, topic: str, event: CloudEvent) -> bool:
    key = f"processed:{event.id}"
    if not await shared(services.redis).set(key, "1", nx=True, ex=7 * 86400):
        return False
    try:
        tenant = str(event.data.get("tenant_id") or event.tenantid or "")
        if event.type == "ahanroba.talent.imported":
            count = await index_pages(services, tenant, str(event.data["batch_id"]))
            log.info(
                "batch_indexed", tenant_id=tenant, batch_id=event.data["batch_id"], count=count
            )
        elif event.type == "ahanroba.index.requested":
            ids = [str(i) for i in event.data.get("talent_ids", [])]
            if event.data.get("op") == "delete":
                await services.index.delete(tenant, ids)
            else:
                await index_ids(services, tenant, ids)
        elif event.type == "ahanroba.tenant.deleted":
            await services.index.delete_tenant(tenant)
    except Exception:
        await shared(services.redis).delete(key)
        raise
    return True
