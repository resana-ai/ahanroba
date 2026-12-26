import time
from collections.abc import Callable
from typing import Any

import pytest

from ahanroba_common.grounding import settle_assessment
from ahanroba_common.queryparse import years_in
from ahanroba_common.sensitive import SensitiveAttribute, detect_sensitive_terms
from ahanroba_common.telemetry import scrub_pii

# Text that users and fuzzers send: one long run that every unanchored "\d+", "\s*" or "\S*"
# would rescan from each of its characters, which once took minutes at this length.
RUNS = ["0" * 20_000, "۰" * 20_000, "ی" * 20_000, "5ساله" * 4_000, "a" * 20_000, "\t" * 20_000]


def _quick(check: Callable[[str], Any], text: str) -> None:
    started = time.perf_counter()
    check(text)
    assert time.perf_counter() - started < 1.0


@pytest.mark.parametrize("text", RUNS)
def test_sensitive_terms_are_found_in_linear_time(text: str) -> None:
    _quick(detect_sensitive_terms, text)


@pytest.mark.parametrize("text", RUNS)
def test_years_are_read_in_linear_time(text: str) -> None:
    _quick(years_in, text)


@pytest.mark.parametrize("text", RUNS)
def test_requirements_are_settled_in_linear_time(text: str) -> None:
    _quick(
        lambda t: settle_assessment({}, [{"text": t}], {"skills": [], "experience_years": 3}), text
    )


@pytest.mark.parametrize("text", [*RUNS, "a" * 20_000 + "@"])
def test_logs_are_scrubbed_in_linear_time(text: str) -> None:
    _quick(lambda t: scrub_pii(None, "info", {"event": "x", "detail": t}), text)


def test_the_faster_patterns_still_read_what_they_did() -> None:
    assert SensitiveAttribute.AGE in detect_sensitive_terms("۲۵ ساله")
    assert SensitiveAttribute.AGE in detect_sensitive_terms("12345 years old")
    assert detect_sensitive_terms("سابقه‌ی کاری ۶ ساله در فین‌تک") == []
    assert years_in("پنجسال سابقه") == 5
    assert years_in("12 years of Go") == 12
    assert scrub_pii(None, "info", {"event": "x", "detail": "mail sara@example.com now"}) == {
        "event": "x",
        "detail": "mail [email] now",
    }
