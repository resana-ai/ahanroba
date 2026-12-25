"""The ledger keeps rials distinct from dollar-denominated model usage."""

import pytest

from ahanroba_agent.db import LedgerEntry, MissionRun
from ahanroba_agent.playbook import Paused, _charge, _ledger_line


def test_only_zero_dollars_can_be_recorded_without_a_rial_price() -> None:
    assert _charge({"cost_usd": 0.0}) == (0, 0)
    assert _charge({"cost": {"amount": 12900, "currency": "IRR", "refund": 190}}) == (12900, 190)
    for raw in [
        {"cost_usd": 0.03},
        {"cost": {"currency": "USD", "amount": 2}},
        {"cost": {"currency": "IRR", "amount": 10, "refund": 11}},
        {"cost": {"amount": True}},
    ]:
        with pytest.raises(Paused):
            _charge(raw)


def test_one_billed_operation_carries_its_brief_and_stable_receipt() -> None:
    task = MissionRun(mission_id="msn_a", tenant_id="org_b", core_run_ref="run_c")
    entry = LedgerEntry(
        id=19,
        tenant_id=task.tenant_id,
        mission_id=task.mission_id,
        step="assess",
        action="ai.candidate_assessor",
        cost=12710,
        detail={"amount_irr": 12900, "refund_irr": 190},
    )
    expected = _ledger_line(task, entry, "apr_d")
    assert expected["cost"] == {
        "kind": "mission_settlement",
        "receipt": "debit_19",
        "currency": "IRR",
        "amount": 12900,
        "refund": 190,
    }
    assert expected["approval_id"] == "apr_d"
    assert expected["run_ref"] == task.core_run_ref
    assert expected == _ledger_line(task, entry, "apr_d")
    entry.action = "ai.mission_planner"
    assert _ledger_line(task, entry, "apr_d").get("approval_id") is None
    entry.action = "shortlist_ready"
    assert _ledger_line(task, entry, "apr_d")["cost"] is None
