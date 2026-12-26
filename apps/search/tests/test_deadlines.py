import asyncio

import pytest

from ahanroba_search import service

pytestmark = pytest.mark.anyio


async def test_late_ai_work_keeps_running_after_the_deadline() -> None:
    finished: list[str] = []

    async def slow() -> str:
        await asyncio.sleep(0.05)
        finished.append("done")
        return "done"

    task = asyncio.create_task(slow())
    assert not await service._within(task, 0.001)
    assert task in service._WARMING
    await asyncio.sleep(0.1)
    assert finished == ["done"]
    assert task not in service._WARMING


async def test_work_inside_the_deadline_is_returned() -> None:
    async def quick() -> str:
        return "ok"

    task = asyncio.create_task(quick())
    assert await service._within(task, 1.0)
    assert task.result() == "ok"


async def test_failed_background_work_is_collected() -> None:
    async def broken() -> None:
        await asyncio.sleep(0.01)
        raise TimeoutError

    task = asyncio.create_task(broken())
    assert not await service._within(task, 0.001)
    await asyncio.sleep(0.05)
    assert task not in service._WARMING
