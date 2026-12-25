import time
from datetime import date

import pytest

from resana_core.services.documents import rule_fields
from resana_core.services.inbound import strip_quoted

# A pasted CV or an inbound mail can hold one huge line or thousands of blank lines; both
# were once rescanned from every character.
RUNS = [" " * 20_000, "\n" * 20_000, " \n" * 10_000, "a" * 20_000 + "@", "0" * 20_000]


@pytest.mark.parametrize("text", RUNS)
def test_cv_fields_are_read_in_linear_time(text: str) -> None:
    started = time.perf_counter()
    rule_fields(text, date(2026, 1, 1))
    assert time.perf_counter() - started < 1.0


@pytest.mark.parametrize("text", RUNS)
def test_quoted_replies_are_cut_in_linear_time(text: str) -> None:
    started = time.perf_counter()
    strip_quoted("Yes, interested.\n" + text + "\nFrom: Sara <sara@example.com>")
    assert time.perf_counter() - started < 1.0


def test_quoted_replies_are_cut_where_they_were() -> None:
    assert strip_quoted("Sounds good\n\n  On Mon, Sara wrote:\n> hi") == "Sounds good"
    assert strip_quoted("ممنون\n\nدر تاریخ ۱۴۰۳ سارا نوشت:\n> سلام") == "ممنون"
    assert strip_quoted("ok\n-----Original Message-----\nFrom: x") == "ok"
