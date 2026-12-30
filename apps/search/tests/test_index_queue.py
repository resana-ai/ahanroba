"""Exercise delivery through the real worker with a finite broker and document sink."""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest

from ahanroba_common.events import CloudEvent, Topics, make_event
from ahanroba_common.spare import OwnStore
from ahanroba_search import indexer, worker


def request(tenant: str, *ids: str, op: str = "upsert") -> CloudEvent:
    return make_event(
        "ahanroba.index.requested",
        {"tenant_id": tenant, "talent_ids": list(ids), "op": op},
        tenant_id=tenant,
    )


def services() -> SimpleNamespace:
    async def documents(method: str, path: str, *, json: dict) -> dict:
        assert (method, path) == ("POST", "/internal/v1/talent/docs")
        return {
            "items": [
                {"tenant_id": json["tenant_id"], "id": person, "skills": ["go"]}
                for person in json["ids"]
            ]
        }

    return SimpleNamespace(
        redis=OwnStore(),
        api=SimpleNamespace(call=AsyncMock(side_effect=documents)),
        platform=SimpleNamespace(embeddings=AsyncMock(return_value=[])),
        index=AsyncMock(),
        settings=SimpleNamespace(kafka_bootstrap="broker", consumer_group="search"),
    )


async def deliver(s: SimpleNamespace, *partitions: list[CloudEvent | bytes]) -> AsyncMock:
    stop = asyncio.Event()
    partitioned = {
        p: [
            SimpleNamespace(
                offset=n,
                topic=Topics.INT_INDEX,
                value=event if isinstance(event, bytes) else event.to_bytes(),
            )
            for n, event in enumerate(events)
        ]
        for p, events in enumerate(partitions)
    }
    consumer = AsyncMock()
    consumer.getmany.return_value = partitioned
    consumer.commit.side_effect = stop.set
    retained = AsyncMock()
    with (
        patch("aiokafka.AIOKafkaConsumer", return_value=consumer) as connect,
        patch("ahanroba_common.bus.KafkaBus.pass_on", retained),
    ):
        await asyncio.wait_for(worker.consume(s, stop), 5)
    assert connect.call_args.kwargs["metadata_max_age_ms"] == 10_000
    consumer.commit.assert_awaited_once()
    consumer.stop.assert_awaited_once()
    return retained


@pytest.mark.anyio
async def test_queued_changes_load_current_documents_once_per_partition() -> None:
    s = services()
    queued = [request("studio", str(i % 24)) for i in range(96)]
    other = [request("studio", "55"), request("studio", "56")]
    retained = await deliver(s, queued, other)
    retained.assert_not_awaited()
    assert s.index.put_documents.await_count == 2
    assert s.index.put_vectors.await_count == 2
    assert [c.kwargs["json"]["ids"] for c in s.api.call.await_args_list] == [
        [str(i) for i in range(24)],
        ["55", "56"],
    ]
    await deliver(s, queued, other)
    assert s.index.put_documents.await_count == 2
    assert not await indexer.handle(s, Topics.INT_INDEX, queued[1])


@pytest.mark.anyio
async def test_no_fold_across_tenant_delete_or_unreadable_payload() -> None:
    s = services()
    retained = await deliver(
        s,
        [
            request("east", "a"),
            request("east", "b"),
            request("east", "b", op="delete"),
            request("east", "c"),
            request("west", "d"),
            request("west", "e"),
            b"broken",
            request("west", "f"),
        ],
    )
    retained.assert_awaited_once_with(Topics.INT_INDEX, b"broken")
    assert [c.kwargs["json"] for c in s.api.call.await_args_list] == [
        {"tenant_id": "east", "ids": ["a", "b"]},
        {"tenant_id": "east", "ids": ["c"]},
        {"tenant_id": "west", "ids": ["d", "e"]},
        {"tenant_id": "west", "ids": ["f"]},
    ]
    assert [call[0] for call in s.index.mock_calls] == [
        "put_documents",
        "put_vectors",
        "delete",
        "put_documents",
        "put_vectors",
        "put_documents",
        "put_vectors",
        "put_documents",
        "put_vectors",
    ]


@pytest.mark.anyio
async def test_failed_bulk_releases_only_its_own_claims_for_individual_retry() -> None:
    s = services()
    old = request("studio", "old")
    await s.redis.set(f"processed:{old.id}", "1")
    s.index.put_documents.side_effect = [RuntimeError("partial write"), None, None]
    events = [old, request("studio", "a"), request("studio", "b")]
    retained = await deliver(s, events)
    retained.assert_not_awaited()
    assert [c.kwargs["json"]["ids"] for c in s.api.call.await_args_list] == [
        ["a", "b"],
        ["a"],
        ["b"],
    ]
    assert s.index.put_vectors.await_count == 2
    await deliver(s, events)
    assert s.api.call.await_count == 3


@pytest.mark.anyio
async def test_cancelled_and_ineligible_work_are_unclaimed() -> None:
    s = services()
    group = [request("studio", "a"), request("studio", "b")]
    assert await indexer.handle_upserts(s, Topics.TALENT, group) == 0
    full = request("studio", *["person"] * indexer.PAGE)
    assert await indexer.handle_upserts(s, Topics.INT_INDEX, [full, *group]) == 0
    mismatch = request("east", "c")
    mismatch.tenantid = "studio"
    assert await indexer.handle_upserts(s, Topics.INT_INDEX, [group[0], mismatch]) == 0
    s.api.call.assert_not_awaited()
    s.index.put_documents.side_effect = asyncio.CancelledError()
    with pytest.raises(asyncio.CancelledError):
        await indexer.handle_upserts(s, Topics.INT_INDEX, group)
    s.index.put_documents.side_effect = None
    assert await indexer.handle_upserts(s, Topics.INT_INDEX, group) == 2
    assert s.index.put_vectors.await_count == 1
