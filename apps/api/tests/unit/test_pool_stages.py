from datetime import UTC, datetime, timedelta

import pytest
from hypothesis import given
from hypothesis import strategies as st

from ahanroba_api.domain.enums import PoolStage, ReplyClass
from ahanroba_api.domain.stages import StageChange, after_delivery, after_reply, funnel
from ahanroba_api.domain.texts import has_text

stages = st.sampled_from(list(PoolStage))
classes = st.sampled_from(list(ReplyClass))


def test_a_delivered_message_only_moves_new_people_to_contacted() -> None:
    assert after_delivery(PoolStage.NEW) == PoolStage.CONTACTED
    for stage in set(PoolStage) - {PoolStage.NEW}:
        assert after_delivery(stage) is None


@pytest.mark.parametrize(
    ("klass", "expected"),
    [
        (ReplyClass.INTERESTED, PoolStage.INTERESTED),
        (ReplyClass.NOT_NOW, PoolStage.NOT_NOW),
        (ReplyClass.NOT_INTERESTED, PoolStage.NOT_A_FIT),
        (ReplyClass.UNSUBSCRIBE, PoolStage.NOT_A_FIT),
        (ReplyClass.OTHER, PoolStage.REPLIED),
        (ReplyClass.AUTO_REPLY, None),
    ],
)
def test_replies_to_a_first_message_set_the_stage(
    klass: ReplyClass, expected: PoolStage | None
) -> None:
    assert after_reply(PoolStage.CONTACTED, klass, set_by_person=False) == expected


def test_the_latest_reply_wins_over_an_earlier_one() -> None:
    assert (
        after_reply(PoolStage.INTERESTED, ReplyClass.NOT_NOW, set_by_person=False)
        == PoolStage.NOT_NOW
    )
    assert (
        after_reply(PoolStage.NOT_NOW, ReplyClass.INTERESTED, set_by_person=False)
        == PoolStage.INTERESTED
    )
    assert (
        after_reply(PoolStage.NOT_A_FIT, ReplyClass.INTERESTED, set_by_person=False)
        == PoolStage.INTERESTED
    )


def test_a_reply_that_needs_review_does_not_undo_a_clear_answer() -> None:
    for stage in (PoolStage.INTERESTED, PoolStage.NOT_NOW, PoolStage.NOT_A_FIT):
        assert after_reply(stage, ReplyClass.OTHER, set_by_person=False) is None


def test_a_recruiters_not_a_fit_outlasts_the_persons_replies() -> None:
    for klass in ReplyClass:
        assert after_reply(PoolStage.NOT_A_FIT, klass, set_by_person=True) is None


@given(classes, st.booleans())
def test_people_handed_off_to_kadr_stay_there(klass: ReplyClass, by_person: bool) -> None:
    assert after_reply(PoolStage.HANDED_OFF, klass, set_by_person=by_person) is None


@given(stages, classes, st.booleans())
def test_an_automatic_move_always_changes_the_stage(
    stage: PoolStage, klass: ReplyClass, by_person: bool
) -> None:
    assert after_reply(stage, klass, set_by_person=by_person) != stage


def test_every_stage_has_a_label() -> None:
    assert all(has_text(f"pool.stage.{stage}") for stage in PoolStage)


DAY0 = datetime(2026, 10, 1, 9, tzinfo=UTC)


def change(person: str, stage: PoolStage, days: float, reason: str = "manual") -> StageChange:
    return StageChange(person, stage, reason, DAY0 + timedelta(days=days))


def test_the_funnel_counts_each_person_up_to_the_furthest_step() -> None:
    out = funnel(
        [
            change("a", PoolStage.CONTACTED, 0, "delivered"),
            change("a", PoolStage.REPLIED, 2, "reply:other"),
            change("a", PoolStage.INTERESTED, 4, "reply:interested"),
            change("b", PoolStage.CONTACTED, 0, "delivered"),
            change("b", PoolStage.NOT_NOW, 4, "reply:not_now"),
            change("c", PoolStage.CONTACTED, 1, "delivered"),
            change("d", PoolStage.HANDED_OFF, 3, "kadr"),
        ],
        added=5,
    )
    assert out | {"reply_rate": 0, "interest_rate": 0, "handoff_rate": 0} == {
        "added": 5,
        "contacted": 4,
        "replied": 3,
        "interested": 2,
        "handed_off": 1,
        "not_a_fit": 0,
        "reply_rate": 0,
        "interest_rate": 0,
        "handoff_rate": 0,
        "median_days_to_reply": 3.0,
        "median_days_to_interested": 4.0,
    }
    assert (out["reply_rate"], out["interest_rate"], out["handoff_rate"]) == (0.75, 0.667, 0.5)


def test_a_not_a_fit_counts_as_an_answer_only_when_a_reply_set_it() -> None:
    out = funnel(
        [
            change("a", PoolStage.CONTACTED, 0, "delivered"),
            change("a", PoolStage.NOT_A_FIT, 1, "reply:not_interested"),
            change("b", PoolStage.NOT_A_FIT, 1),
        ],
        added=0,
    )
    assert (out["contacted"], out["replied"], out["not_a_fit"]) == (1, 1, 2)
    assert out["median_days_to_reply"] == 1.0


def test_changes_are_read_in_time_order_and_moving_back_keeps_what_was_reached() -> None:
    out = funnel(
        [
            change("a", PoolStage.NOT_NOW, 6, "reply:not_now"),
            change("a", PoolStage.INTERESTED, 2, "reply:interested"),
            change("a", PoolStage.CONTACTED, 1, "delivered"),
        ],
        added=1,
    )
    assert (out["contacted"], out["replied"], out["interested"]) == (1, 1, 1)
    assert out["median_days_to_reply"] == out["median_days_to_interested"] == 1.0


def test_an_empty_period_has_no_rates() -> None:
    out = funnel([], added=0)
    assert out["contacted"] == out["handed_off"] == 0
    assert out["reply_rate"] is None
    assert out["median_days_to_reply"] is None
