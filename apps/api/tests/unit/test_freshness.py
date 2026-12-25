from datetime import UTC, date, datetime, timedelta

from ahanroba_api.domain.freshness import (
    CONTACT_BUCKETS,
    RESUME_BUCKETS,
    contact_bucket,
    contact_edges,
    is_quiet,
    ordered,
    quiet_since,
    resume_bucket,
    resume_edges,
    share,
)

TODAY = date(2026, 11, 12)
NOW = datetime(2026, 11, 12, 9, 0, tzinfo=UTC)


def test_a_resume_ages_through_four_bands_and_a_missing_one_has_its_own() -> None:
    assert resume_bucket(None, TODAY) == "none"
    assert resume_bucket(TODAY, TODAY) == "fresh"
    assert resume_bucket(TODAY - timedelta(days=182), TODAY) == "fresh"
    assert resume_bucket(TODAY - timedelta(days=183), TODAY) == "recent"
    assert resume_bucket(TODAY - timedelta(days=365), TODAY) == "recent"
    assert resume_bucket(TODAY - timedelta(days=366), TODAY) == "aging"
    assert resume_bucket(TODAY - timedelta(days=730), TODAY) == "aging"
    assert resume_bucket(TODAY - timedelta(days=731), TODAY) == "stale"
    assert resume_edges(TODAY) == (date(2026, 5, 14), date(2025, 11, 12), date(2024, 11, 12))


def test_the_last_contact_falls_in_one_of_six_bands() -> None:
    assert contact_bucket(None, NOW) == "never"
    assert contact_bucket(NOW, NOW) == "d30"
    assert contact_bucket(NOW - timedelta(days=30), NOW) == "d30"
    assert contact_bucket(NOW - timedelta(days=31), NOW) == "d90"
    assert contact_bucket(NOW - timedelta(days=91), NOW) == "d180"
    assert contact_bucket(NOW - timedelta(days=181), NOW) == "d365"
    assert contact_bucket(NOW - timedelta(days=366), NOW) == "older"
    assert len(contact_edges(NOW)) == 4
    assert {contact_bucket(NOW - timedelta(days=d), NOW) for d in range(0, 800, 7)} == set(
        CONTACT_BUCKETS
    ) - {"never"}


def test_quiet_means_no_contact_in_half_a_year_or_ever() -> None:
    assert is_quiet(None, NOW)
    assert is_quiet(NOW - timedelta(days=181), NOW)
    assert not is_quiet(NOW - timedelta(days=180), NOW)
    assert not is_quiet(NOW, NOW)
    assert quiet_since(NOW) == NOW - timedelta(days=180)


def test_shares_and_the_fixed_order_of_bands() -> None:
    assert share(1, 3) == 0.3333
    assert share(0, 5) == 0.0
    assert share(2, 0) is None
    assert ordered({"stale": 2, "fresh": 5}, RESUME_BUCKETS, "bucket") == [
        {"bucket": "fresh", "records": 5},
        {"bucket": "recent", "records": 0},
        {"bucket": "aging", "records": 0},
        {"bucket": "stale", "records": 2},
        {"bucket": "none", "records": 0},
    ]
