import string

import pytest

from ahanroba_api.domain.texts import TEXTS, notification_text, text


def placeholders(template: str) -> set[str]:
    return {name for _, name, _, _ in string.Formatter().parse(template) if name}


@pytest.mark.parametrize("key", sorted(TEXTS))
def test_every_text_exists_in_both_languages_with_the_same_placeholders(key: str) -> None:
    en, fa = TEXTS[key]
    assert en.strip()
    assert fa.strip()
    assert placeholders(en) == placeholders(fa)


def test_english_is_the_default_and_persian_gets_persian_digits() -> None:
    assert text("notify.import_finished.title", "en", created=12, merged=3) == (
        "Import finished: 12 new records, 3 merged"
    )
    assert text("notify.import_finished.title", "de", created=12, merged=3).startswith("Import")
    assert text("notify.import_finished.title", "fa", created=12, merged=3) == (
        "import تمام شد: ۱۲ رکورد تازه، ۳ ادغام"
    )


def test_format_specs_apply_before_digits_are_localised() -> None:
    params = {"unsubscribes": 0.034, "complaints": 0.0012}
    assert text("notify.sender_suspended.body", "en", **params) == (
        "Unsubscribe rate 3.4% · complaints 0.12% over 7 days"
    )
    assert text("notify.sender_suspended.body", "fa", **params) == (
        "نرخ لغو ۳.۴% · شکایت ۰.۱۲% در ۷ روز"
    )


def test_user_text_keeps_its_own_digits() -> None:
    assert text("notify.task_due_overdue.title", "fa", title="Q3 2026 review") == (
        "گذشته: Q3 2026 review"
    )


def test_notification_bodies_are_optional() -> None:
    title, body = notification_text(
        {"key": "reply_interested", "params": {"name": "Leila", "campaign": None}}, "en"
    )
    assert title == "Interested reply from Leila"
    assert body is None
    title, body = notification_text(
        {"key": "reply_interested", "params": {"name": "لیلا", "campaign": "Backend"}}, "fa"
    )
    assert title == "پاسخ «علاقه‌مندم» از لیلا"
    assert body == "Backend"
    assert notification_text({"key": "contact_request_accepted"}, "en") == (
        "Your contact request was accepted",
        None,
    )
