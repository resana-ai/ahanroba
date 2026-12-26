from ahanroba_common.grounding import (
    evidence_grounded,
    grounded_reasons,
    reason_problems,
    screen_plan,
    settle_assessment,
)

RECORD = {
    "headline": "Backend engineer",
    "skills": ["go", "postgresql"],
    "experience_years": 6,
    "industries": ["fintech"],
    "city": "tehran",
}


def test_reasons_citing_only_the_record_are_kept() -> None:
    reasons = [
        {"text": "6 years of backend experience", "ref": "experience_years"},
        {"text": "Skilled in Go and PostgreSQL", "ref": "skills"},
        {"text": "Based in tehran", "ref": "city"},
    ]
    assert grounded_reasons(reasons, RECORD) == reasons


def test_reasons_with_claims_outside_the_record_are_dropped() -> None:
    assert reason_problems(
        {"text": "Meets the 5 year minimum", "ref": "experience_years"}, RECORD
    ) == ["number:5"]
    assert reason_problems({"text": "Knows Kubernetes well", "ref": "skills"}, RECORD) == [
        "skill:kubernetes"
    ]
    assert reason_problems({"text": "An amazing engineer", "ref": "headline"}, RECORD) == [
        "flattery:amazing"
    ]
    assert reason_problems({"text": "Young backend engineer", "ref": "headline"}, RECORD) == [
        "sensitive:age"
    ]
    assert reason_problems({"text": "Works remotely", "ref": "remote_ok"}, RECORD) == ["ref"]
    assert reason_problems({"text": "In fintech", "ref": "industries"}, {"industries": []}) == [
        "ref"
    ]
    assert (
        grounded_reasons([{"text": "Meets the 5 year minimum", "ref": "skills"}, "x"], RECORD) == []
    )
    assert grounded_reasons(None, RECORD) == []


CANDIDATE = {
    "headline": "Backend engineer",
    "skills": ["go", "postgresql", "redis"],
    "experience_years": 5,
    "city": "تهران",
    "experiences": [{"company": "Snapp", "title": "Backend engineer", "current": True}],
}
REQUIREMENTS = [
    {"text": "Go", "kind": "must"},
    {"text": "PostgreSQL", "kind": "must"},
    {"text": "Kafka", "kind": "must"},
    {"text": "4+ years of experience", "kind": "must"},
    {"text": "Startup experience", "kind": "must"},
    {"text": "Redis", "kind": "nice"},
]


def test_evidence_must_quote_the_cited_field() -> None:
    assert evidence_grounded("skills", "go", CANDIDATE)
    assert evidence_grounded("experiences", "Snapp backend", CANDIDATE)
    assert evidence_grounded("experience_years", "۵", CANDIDATE)
    assert not evidence_grounded("skills", "kafka", CANDIDATE)
    assert not evidence_grounded("industries", "fintech", CANDIDATE)
    assert not evidence_grounded("skills", " ", CANDIDATE)


def test_skill_and_experience_requirements_are_decided_from_the_record() -> None:
    settled = settle_assessment(
        {
            "reasons": [
                {"text": "Go is listed", "evidence_field": "skills"},
                {"text": "Works in fintech", "evidence_field": "industries"},
                {"text": "Knows Kafka", "evidence_field": "skills"},
                {"text": "12 years of Go", "evidence_field": "experience_years"},
            ],
            "gaps": [],
            "evidence": [
                {"requirement": "Go", "field": "skills", "value": "go"},
                {"requirement": "PostgreSQL", "field": "skills", "value": "mysql"},
                {"requirement": "Kafka", "field": "experiences", "value": "Snapp"},
            ],
        },
        REQUIREMENTS,
        CANDIDATE,
    )
    assert settled["gaps"] == ["Kafka", "Startup experience"]
    assert settled["evidence"] == [
        {"requirement": "Go", "field": "skills", "value": "go"},
        {"requirement": "PostgreSQL", "field": "skills", "value": "postgresql"},
        {"requirement": "4+ years of experience", "field": "experience_years", "value": "5"},
        {"requirement": "Redis", "field": "skills", "value": "redis"},
    ]
    assert settled["reasons"] == [{"text": "Go is listed", "evidence_field": "skills"}]


def test_model_evidence_decides_requirements_rules_cannot() -> None:
    out = {
        "reasons": [],
        "gaps": [],
        "evidence": [
            {"requirement": "startup experience", "field": "experiences", "value": "Snapp"},
        ],
    }
    here = settle_assessment(out, REQUIREMENTS, CANDIDATE)
    there = settle_assessment(out, REQUIREMENTS, {**CANDIDATE, "city": "اصفهان"})
    assert here["gaps"] == there["gaps"] == ["Kafka"]
    junior = settle_assessment(out, REQUIREMENTS, {**CANDIDATE, "experience_years": 2})
    assert junior["gaps"] == ["Kafka", "4+ years of experience"]
    unknown = settle_assessment(out, REQUIREMENTS, {"skills": ["go", "postgresql"]})
    assert "4+ years of experience" in unknown["gaps"]


def test_sensitive_requirements_move_to_rejected() -> None:
    screened = screen_plan(
        {
            "requirements": [
                {"text": "حسابداری", "kind": "must"},
                {"text": "کارت پایان خدمت", "kind": "must"},
                {"text": "", "kind": "nice"},
            ],
            "queries": ["حسابدار ارشد", "حسابدار با کارت پایان خدمت", ""],
            "rejected_requirements": [{"text": "مرد", "reason": "gender"}],
        }
    )
    assert screened["requirements"] == [{"text": "حسابداری", "kind": "must"}]
    assert screened["queries"] == ["حسابدار ارشد"]
    assert screened["rejected_requirements"] == [
        {"text": "مرد", "reason": "gender"},
        {"text": "کارت پایان خدمت", "reason": "military_service"},
    ]
