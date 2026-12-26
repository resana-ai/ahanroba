from datetime import UTC, date, datetime, timedelta

from ahanroba_search.filters import Filters
from ahanroba_search.service import _canonical


def test_tenant_and_active_status_always_filter() -> None:
    assert Filters().to_opensearch("org_a") == [
        {"term": {"tenant_id": "org_a"}},
        {"term": {"status": "active"}},
    ]
    assert Filters(include_archived=True).to_opensearch("org_a") == [
        {"term": {"tenant_id": "org_a"}}
    ]


def test_city_or_remote_when_both_are_asked() -> None:
    clauses = Filters(locations=("tehran",), remote_ok=True).to_opensearch("org_a")
    assert {
        "bool": {
            "should": [{"terms": {"city": ["tehran"]}}, {"term": {"remote_ok": True}}],
            "minimum_should_match": 1,
        }
    } in clauses
    assert {"terms": {"city": ["tehran"]}} in Filters(locations=("tehran",)).to_opensearch("o")
    assert {"term": {"remote_ok": True}} in Filters(remote_ok=True).to_opensearch("o")


def test_every_hard_filter_becomes_a_clause() -> None:
    created = datetime(2026, 1, 1, tzinfo=UTC)
    clauses = Filters(
        min_years=5,
        sources=("cv_upload",),
        contactable_only=True,
        created_after=created,
        restrict_ids=frozenset({"tal_b", "tal_a"}),
    ).to_opensearch("org_a")
    assert {"ids": {"values": ["tal_a", "tal_b"]}} in clauses
    assert {"range": {"experience_years": {"gte": 5}}} in clauses
    assert {"terms": {"sources": ["cv_upload"]}} in clauses
    assert {"term": {"contactable": True}} in clauses
    assert {"range": {"created_at": {"gte": created.isoformat()}}} in clauses


def test_skills_or_roles_must_match_at_least_one() -> None:
    clauses = Filters(skills=("go",), roles=("backend",)).to_opensearch("org_a")
    assert {
        "bool": {
            "should": [{"terms": {"skills": ["go"]}}, {"terms": {"roles": ["backend"]}}],
            "minimum_should_match": 1,
        }
    } in clauses


def test_freshness_counts_back_whole_months() -> None:
    today = date(2026, 10, 16)
    assert Filters().fresh_cutoff(today) is None
    assert Filters(fresh_within_months=6).fresh_cutoff(today) == today - timedelta(days=183)
    cutoff = Filters(fresh_within_months=12).fresh_cutoff()
    assert cutoff is not None
    clauses = Filters(fresh_within_months=12).to_opensearch("org_a")
    assert {"range": {"resume_date": {"gte": cutoff.isoformat()}}} in clauses


def test_from_dict_accepts_single_strings_and_iso_dates() -> None:
    parsed = Filters.from_dict(
        {
            "roles": "backend",
            "skills": ["go", "", "kafka"],
            "locations": ["tehran"],
            "remote_ok": True,
            "min_years": 3,
            "created_after": "2026-01-01T00:00:00+00:00",
        },
        restrict=["tal_1"],
    )
    assert parsed.roles == ("backend",)
    assert parsed.skills == ("go", "kafka")
    assert parsed.created_after == datetime(2026, 1, 1, tzinfo=UTC)
    assert parsed.restrict_ids == frozenset({"tal_1"})
    assert parsed.as_dict() == {
        "roles": ["backend"],
        "seniority": None,
        "skills": ["go", "kafka"],
        "locations": ["tehran"],
        "remote_ok": True,
        "min_years": 3,
        "industries": [],
    }


def test_model_filters_are_mapped_onto_lexicon_keys() -> None:
    parsed = _canonical(
        {
            "skills": ["Go", "Golang", "گولنگ", "Kubernetes"],
            "roles": ["Software Engineer", "backend_engineer", "astronaut"],
            "locations": ["Tehran", "تهران"],
            "industries": ["FinTech"],
            "seniority": "Senior",
            "min_years": 5,
        }
    )
    assert parsed["skills"] == ["go", "kubernetes"]
    assert parsed["roles"] == ["backend_engineer", "software_engineer"]
    assert parsed["locations"] == ["tehran"]
    assert parsed["industries"] == ["fintech"]
    assert parsed["seniority"] == "senior"
    assert parsed["min_years"] == 5
