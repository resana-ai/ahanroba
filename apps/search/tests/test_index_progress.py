"""A new import should be searchable during a cold start of the embedding model."""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest

from ahanroba_common.platform import CoreUnavailable
from ahanroba_search.index.opensearch import OpenSearchQdrantIndex
from ahanroba_search.indexer import upsert_docs


def services() -> SimpleNamespace:
    with (
        patch("ahanroba_search.index.opensearch.AsyncOpenSearch"),
        patch("ahanroba_search.index.opensearch.AsyncQdrantClient"),
    ):
        index = OpenSearchQdrantIndex("http://localhost", "profiles", "http://localhost", "search")
    index._ready = True
    index._os.bulk = AsyncMock(return_value={"errors": False})
    index._qd.collection_exists = AsyncMock(return_value=True)
    index._qd.upsert = AsyncMock()
    return SimpleNamespace(index=index, platform=SimpleNamespace(embeddings=AsyncMock()))


def profile() -> dict[str, object]:
    return {
        "id": "test-person",
        "tenant_id": "studio",
        "headline": "Senior Backend Engineer (Go)",
        "skills": ["go", "postgresql"],
        "status": "active",
        "text": "Payment systems in Go",
    }


@pytest.mark.anyio
async def test_lexical_index_is_ready_before_the_model_responds() -> None:
    s = services()
    loading = asyncio.Event()
    ready = asyncio.Event()

    async def model(texts: list[str]) -> list[list[float]]:
        assert len(texts) == 1
        loading.set()
        await ready.wait()
        return [[0.4, 0.6]]

    s.platform.embeddings.side_effect = model
    batch = asyncio.create_task(upsert_docs(s, "studio", [profile()]))
    try:
        await asyncio.wait_for(loading.wait(), 2)
        s.index._os.bulk.assert_awaited_once()
        data = s.index._os.bulk.await_args.kwargs
        assert data["refresh"] == "wait_for"
        assert data["body"][0]["index"]["routing"] == "studio"
        assert "skill:go" in data["body"][1]["terms"]
        s.index._qd.upsert.assert_not_awaited()
    finally:
        ready.set()
        count = await batch
    assert count == 1
    s.index._os.bulk.assert_awaited_once()
    point = s.index._qd.upsert.await_args.kwargs["points"][0]
    assert point.payload == {"tenant_id": "studio", "talent_id": "test-person"}
    assert point.vector == [0.4, 0.6]


@pytest.mark.anyio
async def test_embedding_outage_keeps_the_searchable_document() -> None:
    s = services()
    s.platform.embeddings.side_effect = CoreUnavailable("embedding model unavailable")
    assert await upsert_docs(s, "studio", [profile()]) == 1
    s.index._os.bulk.assert_awaited_once()
    s.index._qd.upsert.assert_not_awaited()


@pytest.mark.anyio
async def test_partial_bulk_failure_must_not_acknowledge_the_batch() -> None:
    s = services()
    s.index._os.bulk.return_value = {"errors": True}
    s.platform.embeddings.return_value = [[0.4, 0.6]]
    with pytest.raises(RuntimeError, match="index"):
        await upsert_docs(s, "studio", [profile()])
    s.platform.embeddings.assert_not_awaited()
    s.index._qd.upsert.assert_not_awaited()
