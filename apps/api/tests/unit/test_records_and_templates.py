from datetime import UTC, date, datetime, timedelta

import pytest

from ahanroba_api.domain.enums import LawfulBasis, RecordStatus, SourceType
from ahanroba_api.domain.org_settings import OrgSettings, OrgSettingsPatch, apply_patch
from ahanroba_api.domain.records import (
    RetentionPolicy,
    display_initials,
    freshness_warning,
    matches_off_limits,
    merge_fields,
    preferred_name,
    resume_age_label,
    stricter_status,
)
from ahanroba_api.domain.templates import provenance_sentence


def test_merge_prefers_the_newer_resume_and_unions_lists() -> None:
    survivor = {
        "name_fa": "حامد رضایی",
        "name_en": None,
        "headline": "توسعه‌دهنده",
        "skills": ["python"],
        "industries": ["fintech"],
        "companies": ["دیجی"],
        "experiences": [{"title": "Backend", "company": "Digi", "years": 3}],
    }
    other = {
        "name_fa": "حامد رضائی",
        "name_en": "Hamed Rezaei",
        "headline": "مهندس ارشد بک‌اند",
        "skills": ["go", "python"],
        "industries": ["ecommerce"],
        "companies": ["اسنپ"],
        "experiences": [
            {"title": "backend", "company": "digi", "years": 2},
            {"title": "Lead", "company": "Snapp", "years": 2},
        ],
    }
    merged = merge_fields(
        survivor, other, survivor_resume=date(2022, 1, 1), other_resume=date(2025, 6, 1)
    )
    assert merged["headline"] == "مهندس ارشد بک‌اند"
    assert merged["name_en"] == "Hamed Rezaei"
    assert merged["skills"] == ["go", "python"]
    assert merged["industries"] == ["ecommerce", "fintech"]
    assert merged["companies"] == ["اسنپ", "دیجی"]
    assert {e["title"] for e in merged["experiences"]} == {"Backend", "Lead"}


def test_merge_keeps_the_survivor_unless_asked_or_empty() -> None:
    survivor = {"headline": "معمار نرم‌افزار", "name_en": ""}
    other = {"headline": "توسعه‌دهنده", "name_en": "Sara"}
    older = merge_fields(survivor, other, survivor_resume=date(2025, 1, 1), other_resume=None)
    assert older["headline"] == "معمار نرم‌افزار"
    assert older["name_en"] == "Sara"
    chosen = merge_fields(
        survivor,
        other,
        survivor_resume=date(2025, 1, 1),
        other_resume=None,
        choices={"headline": "b"},
    )
    assert chosen["headline"] == "توسعه‌دهنده"
    kept = merge_fields(
        survivor,
        other,
        survivor_resume=None,
        other_resume=date(2025, 1, 1),
        choices={"headline": "a"},
    )
    assert kept["headline"] == "معمار نرم‌افزار"


@pytest.mark.parametrize(
    ("companies", "entries", "expected"),
    [
        (["شرکت اسنپ"], ["اسنپ"], "اسنپ"),
        (["Digikala Co"], ["digikala"], "digikala"),
        (["گروه مالی پارسیان"], ["پارسیان"], "پارسیان"),
        (["کافه بازار"], ["اسنپ"], None),
        ([], ["اسنپ"], None),
        (["اسنپ"], ["شرکت"], None),
    ],
)
def test_off_limits_matching(
    companies: list[str], entries: list[str], expected: str | None
) -> None:
    assert matches_off_limits(companies, entries) == expected


def test_resume_age_and_freshness() -> None:
    today = date(2026, 10, 9)
    assert resume_age_label(None) is None
    assert resume_age_label(date(2022, 4, 1)) == "2022"
    assert resume_age_label(date(2022, 4, 1), "fa") == "۱۴۰۱"
    assert freshness_warning(None, today) is None
    assert freshness_warning(today - timedelta(days=100), today) is None
    assert freshness_warning(date(2022, 4, 1), today) == "CV from 2022; it may be out of date"
    assert freshness_warning(date(2022, 4, 1), today, "fa") == "رزومه‌ی ۱۴۰۱؛ شاید قدیمی باشد"


def test_initials_status_and_retention() -> None:
    assert display_initials(None) == "—"
    assert display_initials("مریم   نوری  اصفهانی") == "م. ن."
    assert (
        stricter_status(RecordStatus.ACTIVE, RecordStatus.DO_NOT_CONTACT)
        == RecordStatus.DO_NOT_CONTACT
    )
    assert stricter_status(RecordStatus.ARCHIVED, RecordStatus.ACTIVE) == RecordStatus.ARCHIVED
    policy = RetentionPolicy(months=12, re_permission_lead_days=60)
    start = datetime(2026, 1, 1, tzinfo=UTC)
    until = policy.retention_until(start)
    assert until.date() == date(2027, 1, 1)
    assert policy.due_for_re_permission(until, until - timedelta(days=30))
    assert not policy.due_for_re_permission(until, until - timedelta(days=90))
    assert not policy.due_for_re_permission(until, until + timedelta(days=1))


@pytest.mark.parametrize(
    ("source", "basis", "fa", "en"),
    [
        (SourceType.MANUAL, LawfulBasis.EXPLICIT_CONSENT, "اجازه دادید", "You agreed in 2025"),
        (SourceType.MANUAL, LawfulBasis.APPLIED_TO_ORG, "درخواست داده بودید", "You applied to"),
        (SourceType.REFERRAL, LawfulBasis.REFERRAL_WITH_CONSENT, "معرفی شدید", "were referred"),
        (SourceType.CV_UPLOAD, LawfulBasis.CANDIDATE_SUBMITTED, "رزومه‌تان را", "You sent your CV"),
        (SourceType.SPREADSHEET, LawfulBasis.CANDIDATE_SUBMITTED, "ثبت شده است", "talent bank"),
    ],
)
def test_provenance_sentences_name_the_source(
    source: SourceType, basis: LawfulBasis, fa: str, en: str
) -> None:
    collected = date(2025, 6, 1)
    persian = provenance_sentence(source, basis, collected, "آژانس نمونه", "fa")
    assert fa in persian
    assert "۱۴۰۴" in persian
    assert "آژانس نمونه" in persian
    english = provenance_sentence(source, basis, collected, "Sample Agency")
    assert en in english
    assert "Sample Agency" in english


def test_provenance_without_a_date() -> None:
    sentence = provenance_sentence(
        SourceType.MANUAL, LawfulBasis.UNKNOWN, None, "آژانس نمونه", "fa"
    )
    assert sentence == "اطلاعات شما در بانک استعداد آژانس نمونه ثبت شده است."
    assert provenance_sentence("manual", "unknown", None, "Acme") == (
        "Your details have been in Acme's talent bank."
    )


def test_org_settings_patch_resets_with_null_and_validates_the_window() -> None:
    current = apply_patch(OrgSettings(), OrgSettingsPatch(send_hours_start="08:00"))
    assert current.send_hours_start == "08:00"
    reset = apply_patch(current, OrgSettingsPatch.model_validate({"send_hours_start": None}))
    assert reset.send_hours_start == "09:00"
    with pytest.raises(ValueError, match="send window"):
        apply_patch(OrgSettings(), OrgSettingsPatch(send_hours_start="22:00"))


def test_names_follow_the_reader_language() -> None:
    assert preferred_name("مریم نوری", "Maryam Nouri") == "Maryam Nouri"
    assert preferred_name("مریم نوری", "Maryam Nouri", "fa") == "مریم نوری"
    assert preferred_name("مریم نوری", None) == "مریم نوری"
    assert preferred_name(None, "Maryam Nouri", "fa") == "Maryam Nouri"
    assert preferred_name(None, None) is None
