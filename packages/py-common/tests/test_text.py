from datetime import date

import pytest
from hypothesis import given
from hypothesis import strategies as st

from ahanroba_common import jalali
from ahanroba_common.ids import is_valid_id, new_id
from ahanroba_common.normalize import (
    fold,
    mask_email,
    mask_phone,
    name_key,
    normalize_email,
    normalize_fa,
    normalize_phone,
    to_fa_digits,
    tokens,
)


def test_ids_are_prefixed_sortable_and_valid() -> None:
    ids = [new_id("tal") for _ in range(50)]
    assert all(is_valid_id(i, "tal") for i in ids)
    assert ids == sorted(ids)
    assert not is_valid_id("tal_short")
    assert not is_valid_id(ids[0], "cmp")


def test_normalize_unifies_arabic_letters_and_digits() -> None:
    assert normalize_fa("علي كريمي  ۱۲۳") == "علی کریمی 123"
    assert normalize_fa("می \u200c خواهم") == "می\u200cخواهم"
    assert fold("فین\u200cتک") == fold("فینتک") == "فینتک"
    assert fold("GoLang") == "golang"


def test_tokens_split_on_zwnj_and_punctuation() -> None:
    assert tokens("برنامه\u200cنویس ارشد Go، تهران") == ["برنامه", "نویس", "ارشد", "go", "تهران"]


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("09121234567", "+989121234567"),
        ("۰۹۱۲۱۲۳۴۵۶۷", "+989121234567"),
        ("9121234567", "+989121234567"),
        ("0098 912 123 4567", "+989121234567"),
        ("+98 (912) 123-4567", "+989121234567"),
        ("+1 415 555 0101", "+14155550101"),
        ("021-88001122", "+982188001122"),
        ("12345", None),
        ("", None),
        ("0912", None),
    ],
)
def test_normalize_phone(raw: str, expected: str | None) -> None:
    assert normalize_phone(raw) == expected


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (" Negar.K@Example.COM ", "negar.k@example.com"),
        ("n.e.g.a.r+jobs@gmail.com", "negar@gmail.com"),
        ("negar@googlemail.com", "negar@gmail.com"),
        ("not-an-email", None),
    ],
)
def test_normalize_email(raw: str, expected: str | None) -> None:
    assert normalize_email(raw) == expected


def test_masks_hide_most_of_the_value() -> None:
    assert mask_email("negar@example.com") == "n•••@example.com"
    assert mask_phone("+989121234567") == "+989•••67"


@pytest.mark.parametrize(
    ("a", "b"),
    [
        ("علی رضایی", "Ali Rezaei"),
        ("محمد حسینی", "Mohammad Hosseini"),
        ("فاطمه کریمی", "Fatemeh Karimi"),
        ("حسین", "Hossein"),
        ("کوروش", "Kourosh"),
        ("نگار", "Negar"),
        ("رضایی علی", "Ali Rezaee"),
    ],
)
def test_name_key_matches_across_scripts(a: str, b: str) -> None:
    assert name_key(a) == name_key(b)
    assert name_key(a)


def test_name_key_distinguishes_different_people() -> None:
    assert name_key("Sara Ahmadi") != name_key("Sina Ahmadi")


@pytest.mark.parametrize(
    ("g", "j"),
    [
        (date(2024, 3, 20), (1403, 1, 1)),
        (date(2025, 3, 21), (1404, 1, 1)),
        (date(2026, 3, 21), (1405, 1, 1)),
        (date(2026, 10, 2), (1405, 7, 10)),
        (date(2019, 3, 21), (1398, 1, 1)),
        (date(2022, 12, 21), (1401, 9, 30)),
    ],
)
def test_jalali_anchors(g: date, j: tuple[int, int, int]) -> None:
    assert jalali.to_jalali(g) == j
    assert jalali.from_jalali(*j) == g


@given(st.dates(min_value=date(1925, 1, 1), max_value=date(2125, 12, 31)))
def test_jalali_round_trip(d: date) -> None:
    assert jalali.from_jalali(*jalali.to_jalali(d)) == d


def test_parse_any_date_reads_jalali_and_gregorian() -> None:
    assert jalali.parse_any_date("۱۴۰۱/۰۵/۱۲") == date(2022, 8, 3)
    assert jalali.parse_any_date("1401") == date(2022, 3, 21)
    assert jalali.parse_any_date("2021-06-01") == date(2021, 6, 1)
    assert jalali.parse_any_date("1401/13/40") is None
    assert jalali.parse_any_date("2021-02-30") is None
    assert jalali.parse_any_date("hello") is None
    assert jalali.parse_any_date("0999") is None


def test_format_jalali() -> None:
    assert jalali.format_jalali(date(2026, 10, 2)) == "۱۴۰۵/۰۷/۱۰"
    assert jalali.format_jalali(date(2026, 10, 2), persian_digits=False, long=True) == "10 مهر 1405"
    assert jalali.jalali_year(date(2022, 8, 3)) == 1401
    assert to_fa_digits(1401) == "۱۴۰۱"


TODAY = date(2026, 10, 21)


@pytest.mark.parametrize(
    ("text", "want"),
    [
        ("پاسخ خودکار: تا ۲۵ مهر ۱۴۰۵ در مرخصی هستم.", date(2026, 10, 17)),
        ("تا اول دی ۱۴۰۵ در مرخصی هستم.", date(2026, 12, 22)),
        ("تا ۰۵/۰۸/۱۴۰۵ در دسترس نیستم.", date(2026, 10, 27)),
        ("از تاریخ ۱۴۰۵/۰۹/۰۵ پاسخ می‌دهم.", date(2026, 11, 26)),
        ("تا ۱۰ آبان برمی‌گردم.", date(2026, 11, 1)),
        ("تا ۱۰ مهر در سفرم.", date(2027, 10, 2)),
        ("Out of office until 2026-10-28.", date(2026, 10, 28)),
        ("Out of office until 15/12/2026.", date(2026, 12, 15)),
        ("Back in the office on January 5, 2027.", date(2027, 1, 5)),
        ("I will return on 3rd November.", date(2026, 11, 3)),
        ("Out of office from 12 Oct to 26 Oct 2026.", date(2026, 10, 26)),
        ("Back on Sept 2.", date(2027, 9, 2)),
    ],
)
def test_stated_dates_are_read_from_replies(text: str, want: date) -> None:
    assert jalali.stated_date(text, TODAY) == want


@pytest.mark.parametrize(
    "text",
    [
        "Out sick, back next week.",
        "This mailbox is not monitored.",
        "سلام، در دسترس نیستم. لطفاً بعداً تماس بگیرید.",
        "با مهر و احترام، تیر آخر را زدیم.",
        "May I call you on Monday?",
        "Order 2026-13-40 is invalid.",
        "تا ۳۱ مهر ۱۴۰۵",
    ],
)
def test_replies_without_a_date_give_none(text: str) -> None:
    assert jalali.stated_date(text, TODAY) is None
