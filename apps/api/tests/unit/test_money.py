"""The mission budget an assistant sends: whole toman in, Rials kept, words back."""

import pytest
from pydantic import TypeAdapter, ValidationError

from ahanroba_api.domain import money
from ahanroba_api.mcp.server import MissionBudget


def refused(amount: int) -> str:
    with pytest.raises(money.ImplausiblePayError) as caught:
        money.ensure_plausible(amount, "mission", money.LIMITS)
    return str(caught.value)


def test_a_lost_million_and_rials_are_refused_with_what_to_send() -> None:
    assert "send 25000" in refused(25)
    assert "send 2500000" in refused(25_000_000)
    for amount in money.MISSION_TOMAN:
        money.ensure_plausible(amount, "mission", money.LIMITS)


def test_persian_digits_and_words() -> None:
    assert TypeAdapter(money.Toman).validate_python("۲٬۵۰۰٬۰۰۰") == 2_500_000
    assert money.amount_in_words(200_000, "mission")["fa"] == "۲۰۰ هزار تومان برای این مأموریت"


def test_an_assistant_is_offered_toman_and_the_mission_keeps_rials() -> None:
    offered = MissionBudget.model_json_schema()["properties"]
    assert "max_ai_cost_toman" in offered
    assert "max_ai_cost" not in offered
    with pytest.raises(ValidationError):
        MissionBudget(max_ai_cost_toman=200_000, max_ai_cost=3_000_000)
