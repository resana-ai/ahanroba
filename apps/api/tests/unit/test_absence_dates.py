from datetime import UTC, date, datetime
from types import SimpleNamespace
from typing import cast
from unittest.mock import AsyncMock

import pytest

from ahanroba_api.campaigns import replies
from ahanroba_api.container import Services
from ahanroba_api.domain.enums import ReplyClass
from ahanroba_api.domain.replies import effects_for, from_model, model_date, reconcile
from ahanroba_common.jalali import from_jalali


@pytest.mark.parametrize(
    ("gregorian", "jalali"),
    [
        ("2027-02-29", None),
        ("20261002", None),
        ("2026-W40-5", None),
        (None, "1405/07/00"),
        (None, "1405/00/01"),
        (None, "1405/13/01"),
        (None, "1405/01/32"),
        (None, "1405/07/31"),
        (None, "1404/12/30"),
        (None, "1405/7/10"),
        (None, "1405/xx/10"),
        (None, "2026/10/02"),
        ("2026-10-03", "1405/07/10"),
        ("2026-10-02", "1405/07/10"),
        (False, "1405/07/10"),
        ("2026-10-02", ""),
    ],
)
def test_malformed_or_dual_calendar_dates_do_not_roll_over(
    gregorian: object, jalali: object
) -> None:
    assert model_date(gregorian, jalali) is None


def test_exact_calendar_boundaries_and_abstention() -> None:
    assert model_date(None, None) is None
    assert model_date("2028-02-29", None) == date(2028, 2, 29)
    assert model_date(None, "1403/12/30") == date(2025, 3, 20)
    assert model_date(None, "1405/06/31") == date(2026, 9, 22)
    assert model_date(None, "1405/07/10") == date(2026, 10, 2)


def test_invalid_snooze_goes_to_review_and_cannot_swallow_an_opt_out() -> None:
    bad = {"class": "not_now", "confidence": 0.95, "snooze_until_jalali": "1405/07/31"}
    reply = reconcile(from_model(bad), "Please contact me later.")
    assert reply.needs_review
    assert reply.klass == ReplyClass.OTHER
    assert effects_for(reply, datetime(2026, 10, 1, tzinfo=UTC)).snooze_until is None
    assert reconcile(from_model(bad), "دیگر پیام ندهید").klass == ReplyClass.UNSUBSCRIBE
    assert from_model({**bad, "class": "unsubscribe"}).klass == ReplyClass.UNSUBSCRIBE
    undated = from_model({"class": "not_now", "confidence": 0.9})
    assert undated.klass == ReplyClass.NOT_NOW
    assert not undated.needs_review


def setup_reply(monkeypatch: pytest.MonkeyPatch, **dates: object) -> tuple[Services, AsyncMock]:
    monkeypatch.setattr(replies, "now", lambda: datetime(2029, 10, 10, 9, tzinfo=UTC))
    answer = {"class": "auto_reply", "confidence": 0.98, **dates}
    chat = AsyncMock(side_effect=[(answer, {})])
    return cast(Services, SimpleNamespace(platform=SimpleNamespace(chat_json=chat))), chat


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("text", "given"),
    [
        ("از ۷ آبان ۱۴۰۸ به دفتر بازمی‌گردم.", None),
        ("از ٧ آبان‌ماه ١٤٠٨ به دفتر برمي‌گردم.", "1408/08/07"),
        ("تا ۷ آبان ۱۴۰۸ در مرخصی هستم.", None),
        ("از تاریخ 7 آبان 1408 پاسخ می‌دهم.", None),
    ],
)
async def test_a_single_return_needs_no_second_guess(
    monkeypatch: pytest.MonkeyPatch, text: str, given: str | None
) -> None:
    services, chat = setup_reply(monkeypatch, return_date_jalali=given)
    reply = await replies.classify(services, text, "practice")
    assert reply.klass == ReplyClass.AUTO_REPLY
    assert not reply.needs_review
    assert reply.return_date == from_jalali(1408, 8, 7)
    chat.assert_awaited_once()


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("text", "given"),
    [
        ("از ۷ آبان ۱۴۰۸ به دفتر بازمی‌گردم.", "1408/07/07"),
        ("از ۷ آبان ۱۴۰۸ به دفتر بازمی‌گردم.", "1408/08/00"),
        ("تا ۳۱ آبان ۱۴۰۸ در مرخصی هستم.", "1408/09/01"),
        ("تاریخ صدور فاکتور ۷ آبان ۱۴۰۸ است.", "1408/08/07"),
        ("از ۷ آبان ۱۴۰۸ به دفتر بازنمی‌گردم.", None),
        ("شاید از ۷ آبان ۱۴۰۸ به دفتر بازمی‌گردم.", None),
        ("از ۷ آبان ۱۴۰۸ برمی‌گردم. مهلت ثبت نام ۱۰ آبان ۱۴۰۸ است.", None),
        ("از ۷ آبان ۱۴۰۸ برمی‌گردم. جلسه 2029-11-19 است.", None),
        ("از ۷ آبان به دفتر بازمی‌گردم.", None),
        ("Out of office until 2029-10-25.", "1408/08/07"),
        ("Back on 2029-10-25 or 2029-10-26.", None),
        ("Back on 2029-10-25. Last invoice dated 2 November 2029.", None),
        ("تا ۱۴۰۴/۱۲/۳۰ در مرخصی هستم.", None),
    ],
)
async def test_conflicts_and_unrelated_dates_require_review(
    monkeypatch: pytest.MonkeyPatch, text: str, given: str | None
) -> None:
    services, chat = setup_reply(monkeypatch, return_date_jalali=given)
    reply = await replies.classify(services, text, "practice")
    assert reply.klass == ReplyClass.AUTO_REPLY
    assert reply.needs_review
    assert reply.return_date is None
    effects = effects_for(reply, datetime(2029, 1, 1, tzinfo=UTC))
    assert not effects.stop_sequence
    assert effects.task is None
    assert effects.shift_next_step_to is None
    chat.assert_awaited_once()


@pytest.mark.anyio
async def test_scheduling_window_and_genuine_undated_reply(monkeypatch: pytest.MonkeyPatch) -> None:
    services, chat = setup_reply(monkeypatch)
    for value, expected in (
        ("2029-10-10", None),
        ("2029-10-11", date(2029, 10, 11)),
        ("2030-02-07", date(2030, 2, 7)),
        ("2030-02-08", None),
    ):
        found = await replies.return_date(services, f"Back on {value}.", "practice")
        assert found == expected
    for text in (
        "Out of office from 12 Oct to 26 Oct 2029.",
        "Out of office from 2029-10-12 until 2029-10-26.",
        "Out of office until 26/10/2029.",
    ):
        assert await replies.return_date(services, text, "practice") == date(2029, 10, 26)
    chat.assert_not_awaited()
    assert await replies.return_date(services, "Away for now.", "practice") is None
    chat.assert_awaited_once()
