import uuid
from collections.abc import Sequence
from typing import Any

import structlog
from opensearchpy import AsyncOpenSearch, NotFoundError
from qdrant_client import AsyncQdrantClient, models

from ahanroba_search.analyzer import doc_roles, doc_terms
from ahanroba_search.filters import Filters
from ahanroba_search.index.base import Hit

log = structlog.get_logger()
NAMESPACE = uuid.UUID("6f1d3c52-5a36-4f0b-9d55-1b6a9b2f4e71")

SETTINGS: dict[str, Any] = {
    "analysis": {
        "char_filter": {
            "zwnj": {"type": "mapping", "mappings": ["\\u200C=>\\u0020", "\\u200D=>\\u0020"]},
        },
        "filter": {
            "fa_stop": {"type": "stop", "stopwords": "_persian_"},
            "en_stop": {"type": "stop", "stopwords": "_english_"},
        },
        "analyzer": {
            "fa_en": {
                "type": "custom",
                "char_filter": ["zwnj"],
                "tokenizer": "standard",
                "filter": [
                    "lowercase",
                    "decimal_digit",
                    "arabic_normalization",
                    "persian_normalization",
                    "fa_stop",
                    "en_stop",
                ],
            }
        },
    }
}

MAPPINGS: dict[str, Any] = {
    "dynamic": False,
    "properties": {
        "tenant_id": {"type": "keyword"},
        "headline": {"type": "text", "analyzer": "fa_en"},
        "text": {"type": "text", "analyzer": "fa_en"},
        "terms": {"type": "keyword"},
        "skills": {"type": "keyword"},
        "roles": {"type": "keyword"},
        "industries": {"type": "keyword"},
        "city": {"type": "keyword"},
        "remote_ok": {"type": "boolean"},
        "experience_years": {"type": "integer"},
        "sources": {"type": "keyword"},
        "status": {"type": "keyword"},
        "contactable": {"type": "boolean"},
        "tags": {"type": "keyword"},
        "pools": {"type": "keyword"},
        "resume_date": {"type": "date"},
        "created_at": {"type": "date"},
        "doc": {"type": "object", "enabled": False},
    },
}


def point_id(talent_id: str) -> str:
    return str(uuid.uuid5(NAMESPACE, talent_id))


class OpenSearchQdrantIndex:
    def __init__(
        self,
        opensearch_url: str,
        index: str,
        qdrant_url: str,
        collection: str,
        *,
        opensearch_auth: tuple[str, str] | None = None,
        qdrant_api_key: str | None = None,
    ) -> None:
        self._os = AsyncOpenSearch(hosts=[opensearch_url], http_auth=opensearch_auth, timeout=10)
        self._qd = AsyncQdrantClient(url=qdrant_url, api_key=qdrant_api_key, timeout=10)
        self._index = index
        self._collection = collection
        self._ready = False
        self._dim: int | None = None

    async def _ensure(self, dim: int | None = None) -> None:
        if not self._ready:
            if not await self._os.indices.exists(index=self._index):
                await self._os.indices.create(
                    index=self._index, body={"settings": SETTINGS, "mappings": MAPPINGS}
                )
            self._ready = True
        if dim is not None and self._dim is None:
            if not await self._qd.collection_exists(self._collection):
                await self._qd.create_collection(
                    self._collection,
                    vectors_config=models.VectorParams(size=dim, distance=models.Distance.COSINE),
                )
                await self._qd.create_payload_index(
                    self._collection, "tenant_id", models.PayloadSchemaType.KEYWORD
                )
            self._dim = dim

    def _source(self, doc: dict[str, Any]) -> dict[str, Any]:
        return {
            "tenant_id": doc["tenant_id"],
            "headline": doc.get("headline"),
            "text": doc.get("text"),
            "terms": sorted({t for t in doc_terms(doc) if ":" in t}),
            "skills": doc.get("skills") or [],
            "roles": sorted(doc_roles(doc)),
            "industries": doc.get("industries") or [],
            "city": doc.get("city"),
            "remote_ok": bool(doc.get("remote_ok")),
            "experience_years": doc.get("experience_years"),
            "sources": doc.get("sources") or [],
            "status": doc.get("status"),
            "contactable": bool(doc.get("contactable")),
            "tags": doc.get("tags") or [],
            "pools": doc.get("pools") or [],
            "resume_date": doc.get("resume_date"),
            "created_at": doc.get("created_at"),
            "doc": doc,
        }

    async def put_documents(self, tenant_id: str, docs: Sequence[dict[str, Any]]) -> None:
        await self._ensure()
        body: list[dict[str, Any]] = []
        for doc in docs:
            body.append({"index": {"_index": self._index, "_id": doc["id"], "routing": tenant_id}})
            body.append(self._source(doc))
        if body:
            result = await self._os.bulk(body=body, refresh="wait_for")
            if result.get("errors"):
                # Do not acknowledge an incomplete page or log candidate fields.
                raise RuntimeError("Search index rejected one or more documents")

    async def put_vectors(
        self, tenant_id: str, docs: Sequence[dict[str, Any]], vectors: Sequence[list[float] | None]
    ) -> None:
        dims = {len(v) for v in vectors if v}
        await self._ensure(next(iter(dims)) if dims else None)
        points = [
            models.PointStruct(
                id=point_id(doc["id"]),
                vector=vector,
                payload={"tenant_id": tenant_id, "talent_id": doc["id"]},
            )
            for doc, vector in zip(docs, vectors, strict=True)
            if vector
        ]
        if points:
            await self._qd.upsert(self._collection, points=points, wait=True)

    async def delete(self, tenant_id: str, ids: Sequence[str]) -> None:
        await self._ensure()
        for talent_id in ids:
            try:
                await self._os.delete(
                    index=self._index, id=talent_id, routing=tenant_id, refresh="wait_for"
                )
            except NotFoundError:
                continue
        if self._dim is not None or await self._qd.collection_exists(self._collection):
            await self._qd.delete(
                self._collection,
                points_selector=models.PointIdsList(points=[point_id(i) for i in ids]),
                wait=True,
            )

    async def delete_tenant(self, tenant_id: str) -> None:
        await self._ensure()
        await self._os.delete_by_query(
            index=self._index, body={"query": {"term": {"tenant_id": tenant_id}}}, refresh=True
        )
        if await self._qd.collection_exists(self._collection):
            await self._qd.delete(
                self._collection,
                points_selector=models.FilterSelector(
                    filter=models.Filter(
                        must=[
                            models.FieldCondition(
                                key="tenant_id", match=models.MatchValue(value=tenant_id)
                            )
                        ]
                    )
                ),
                wait=True,
            )

    async def _query(
        self, tenant_id: str, query: dict[str, Any], k: int, sort: list[Any] | None = None
    ) -> list[Hit]:
        await self._ensure()
        body: dict[str, Any] = {"query": query, "size": k, "_source": False}
        if sort:
            body["sort"] = sort
        resp = await self._os.search(index=self._index, body=body, routing=tenant_id)
        return [Hit(h["_id"], float(h.get("_score") or 0.0)) for h in resp["hits"]["hits"]]

    async def lexical(
        self, tenant_id: str, terms: Sequence[str], filters: Filters, k: int
    ) -> list[Hit]:
        concepts = [t for t in terms if ":" in t]
        words = " ".join(t for t in terms if ":" not in t)
        should: list[dict[str, Any]] = []
        if words:
            should.append({"multi_match": {"query": words, "fields": ["headline^2", "text"]}})
        if concepts:
            should.append({"terms": {"terms": concepts, "boost": 2.0}})
        if not should:
            return []
        query = {
            "bool": {
                "filter": filters.to_opensearch(tenant_id),
                "should": should,
                "minimum_should_match": 1,
            }
        }
        return await self._query(tenant_id, query, k)

    async def browse(self, tenant_id: str, filters: Filters, k: int) -> list[Hit]:
        return await self._query(
            tenant_id,
            {"bool": {"filter": filters.to_opensearch(tenant_id)}},
            k,
            sort=[{"created_at": "desc"}],
        )

    async def semantic(
        self, tenant_id: str, vector: list[float], filters: Filters, k: int
    ) -> list[Hit]:
        if not await self._qd.collection_exists(self._collection):
            return []
        allowed = await self.browse(tenant_id, filters, 10_000)
        if not allowed:
            return []
        must: list[Any] = [
            models.FieldCondition(key="tenant_id", match=models.MatchValue(value=tenant_id)),
            models.HasIdCondition(has_id=[point_id(h.talent_id) for h in allowed]),
        ]
        resp = await self._qd.query_points(
            self._collection,
            query=vector,
            query_filter=models.Filter(must=must),
            limit=k,
            with_payload=True,
        )
        return [Hit(str((p.payload or {})["talent_id"]), float(p.score)) for p in resp.points]

    async def docs(self, tenant_id: str, ids: Sequence[str]) -> dict[str, dict[str, Any]]:
        if not ids:
            return {}
        await self._ensure()
        resp = await self._os.mget(
            index=self._index, body={"ids": list(ids)}, routing=tenant_id, _source_includes=["doc"]
        )
        return {d["_id"]: d["_source"]["doc"] for d in resp["docs"] if d.get("found")}

    async def count(self, tenant_id: str) -> int:
        await self._ensure()
        resp = await self._os.count(
            index=self._index, body={"query": {"term": {"tenant_id": tenant_id}}}
        )
        return int(resp["count"])

    async def tenants(self) -> list[str]:
        await self._ensure()
        resp = await self._os.search(
            index=self._index,
            body={"size": 0, "aggs": {"t": {"terms": {"field": "tenant_id", "size": 10_000}}}},
        )
        return sorted(b["key"] for b in resp["aggregations"]["t"]["buckets"])

    async def ping(self) -> None:
        if not await self._os.ping():
            raise ConnectionError("opensearch unavailable")
        await self._qd.get_collections()

    async def close(self) -> None:
        await self._os.close()
        await self._qd.close()
