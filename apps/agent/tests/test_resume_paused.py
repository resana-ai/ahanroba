from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, call

import pytest

from ahanroba_agent.jobs.resume_paused import run
from ahanroba_agent.playbook import Playbook
from ahanroba_common.internal import ApiRejected
from ahanroba_common.mission_retry import retry_mode
from ahanroba_common.platform import CoreError, CoreUnavailable

BASE = "/internal/v1/missions"


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def services(*responses: object) -> Any:
    return SimpleNamespace(
        api=SimpleNamespace(call=AsyncMock(side_effect=responses)),
        platform=SimpleNamespace(embeddings=AsyncMock(), start_agent_run=AsyncMock()),
    )


def row(id_: str, reason: str, version: object = 7) -> dict[str, Any]:
    return {"tenant_id": "org_x", "id": id_, "reason": reason, "version": version}


@pytest.mark.anyio
async def test_recovery_pages_past_denials_and_respects_a_superseded_claim() -> None:
    older = [row(f"old_{i:03}", "core_error_422") for i in range(500)]
    later = [
        row("manual", "manual"),
        row("removed", "core_error_503"),
        row("superseded", "ai_unavailable"),
        row("retry", "core_error_429"),
    ]
    svc = services(
        {"items": older, "next_cursor": "old_499"},
        {"items": later, "next_cursor": None},
        ApiRejected(404, {}),
        {"stop": True, "status": "cancelled"},
        {"stop": False, "status": "paused", "retry": "plan", "version": 8},
    )
    assert await run(svc) == {"eligible": 3, "claimed": 1}
    svc.platform.embeddings.assert_awaited_once_with(["ping"])
    params = {"status": "paused", "recoverable": True}
    expected = [
        call("GET", BASE, params=params),
        call("GET", BASE, params={**params, "cursor": "old_499"}),
    ]
    expected.extend(
        call(
            "PATCH",
            f"{BASE}/{item['id']}",
            json={"tenant_id": "org_x", "retry_version": 7, "retry_reason": item["reason"]},
        )
        for item in later[1:]
    )
    assert svc.api.call.await_args_list == expected
    svc.platform.start_agent_run.assert_not_awaited()


@pytest.mark.anyio
async def test_outage_through_last_page_and_repeated_cursor() -> None:
    svc = services(
        {"items": [row("a", "matching_unavailable")], "next_cursor": "a"},
        {"items": [row("b", "search_unavailable")]},
    )
    svc.platform.embeddings.side_effect = CoreUnavailable("offline")
    assert await run(svc) == {"eligible": 2, "claimed": 0}
    assert svc.api.call.await_count == 2
    svc.platform.embeddings.assert_awaited_once()
    repeated = services(*[{"items": [], "next_cursor": "m1"}] * 2)
    with pytest.raises(ValueError, match="cursor did not advance"):
        await run(repeated)
    repeated.platform.embeddings.assert_not_awaited()


@pytest.mark.anyio
async def test_claim_requires_current_version_and_precise_transient_reason() -> None:
    svc = services(
        {"stop": False, "status": "running", "version": 2},
        {"stop": False, "status": "running", "retry": "run", "version": 3},
        {"stop": False, "status": "running", "retry": "run", "version": 2},
    )
    playbook = Playbook(svc)
    for version in [None, "1", True, 0, -1, 1.5]:
        assert not await playbook.resume("org", "m", version=version, reason="core_unavailable")
    for reason in ["core_error_403", "core_error_5", "core_error_５０３", "manual", None, []]:
        assert not await playbook.resume("org", "m", version=1, reason=reason)
    svc.api.call.assert_not_awaited()
    for accepted in (False, False, True):
        assert await playbook.resume("org", "m", version=1, reason="core_error_503") is accepted
    assert svc.api.call.await_count == 3
    svc.platform.start_agent_run.assert_not_awaited()


@pytest.mark.anyio
async def test_delayed_work_rechecks_the_decision_before_running() -> None:
    current = {"status": "paused", "status_reason": "ai_unavailable", "version": 8}
    approved = {"confirmed_at": "2026-12-16T13:14:00Z", "confirmed_by": "usr_owner"}
    active = {"status": "running", "version": 8, "brief_preview": approved}
    svc = services(
        current,
        current,
        {**current, "status_reason": "manual"},
        {**current, "brief_preview": {"approval_id": "pending"}},
        active,
        {**active, "brief_preview": {"approval_id": "pending"}},
        {**active, "status": "cancelled"},
    )
    playbook = Playbook(svc)
    for version in (None, 7, 8, 8):
        await playbook.plan("org", "m", retry_version=version)
    for version in (7, 8, 8):
        await playbook.run("org", "m", retry_version=version)
    assert (
        svc.api.call.await_args_list == [call("GET", f"{BASE}/m", params={"tenant_id": "org"})] * 7
    )
    assert retry_mode("ai_unavailable", approved) == "run"
    assert retry_mode("ai_unavailable", None) == "plan"
    assert retry_mode("manual", approved) == "review"
    assert retry_mode("ai_unavailable", {"confirmed_at": True, "confirmed_by": 3}) == "review"


@pytest.mark.anyio
@pytest.mark.parametrize("status", [401, 403, 422, 429, 503])
async def test_planning_preserves_the_core_code_and_current_version(
    status: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    snapshot = {"status": "draft", "version": 3, "created_by": "usr", "title": "Private"}
    svc = services(snapshot)
    svc.platform.start_agent_run.side_effect = CoreError(status, {})
    playbook = Playbook(svc)
    record = SimpleNamespace(core_run_ref=None)
    pause = AsyncMock()
    monkeypatch.setattr(playbook, "_run", AsyncMock(return_value=record))
    monkeypatch.setattr(playbook, "_pause", pause)
    await playbook.plan("org", "m")
    pause.assert_awaited_once_with(record, f"core_error_{status}", expected_version=3)
    assert retry_mode(f"core_error_{status}", None) == (
        "plan" if status in {429, 503} else "review"
    )


@pytest.mark.anyio
async def test_late_failure_cannot_rewrite_a_human_cancellation() -> None:
    svc = services({"stop": True, "status": "cancelled"})
    record = SimpleNamespace(
        tenant_id="org", mission_id="m", core_run_ref="ref", status="cancelled"
    )
    await Playbook(svc)._pause(record, "core_error_403", expected_version=5)
    assert record.status == "cancelled"
    assert svc.api.call.await_args.kwargs["json"]["expected_version"] == 5
