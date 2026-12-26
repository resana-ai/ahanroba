import pytest

from ahanroba_common.lexicon import (
    Kind,
    by_key,
    canonical_city,
    canonical_skill,
    concepts_of,
    expand_terms,
    filter_labels,
    label,
    semantic_tokens,
)
from ahanroba_common.sensitive import (
    SensitiveAttribute,
    detect_sensitive_column,
    detect_sensitive_terms,
    sensitive_filter_keys,
)


@pytest.mark.parametrize("surface", ["Go", "golang", "گولنگ", "GoLang", "go lang"])
def test_go_synonyms_share_one_concept(surface: str) -> None:
    assert canonical_skill(surface) == "go"


def test_unknown_skill_falls_back_to_folded_text() -> None:
    assert canonical_skill("Quantum Basket Weaving") == "quantum basket weaving"


def test_concepts_from_persian_query() -> None:
    keys = {
        (c.kind, c.key)
        for c in concepts_of("برنامه\u200cنویس ارشد Go، تهران یا دورکار، فین\u200cتک")
    }
    assert (Kind.SKILL, "go") in keys
    assert (Kind.SENIORITY, "senior") in keys
    assert (Kind.CITY, "tehran") in keys
    assert (Kind.REMOTE, "remote") in keys
    assert (Kind.INDUSTRY, "fintech") in keys
    assert (Kind.ROLE, "software_engineer") in keys


def test_joined_and_spaced_forms_match() -> None:
    assert canonical_city("Tehroon") == "tehran"
    assert concepts_of("فینتک")[0].key == "fintech"
    assert concepts_of("فین تک")[0].key == "fintech"
    assert concepts_of("back end")[0].key == "backend_engineer"


def test_semantic_tokens_are_script_independent() -> None:
    assert (
        semantic_tokens("گولنگ تهران")
        == semantic_tokens("golang Tehran")
        == ["skill:go", "city:tehran"]
    )


def test_labels_and_expansion() -> None:
    assert label(Kind.CITY, "tehran") == "Tehran"
    assert label(Kind.CITY, "tehran", "fa") == "تهران"
    assert label(Kind.CITY, "atlantis") == "atlantis"
    assert by_key(Kind.SKILL, "go") is not None
    assert "گولنگ" in expand_terms([(Kind.SKILL, "go")])


def test_filter_labels_name_parsed_filters_in_each_locale() -> None:
    filters = {
        "roles": ["backend_engineer"],
        "skills": ["go", "unknown-skill"],
        "locations": ["tehran"],
        "seniority": "senior",
        "min_years": 5,
        "remote_ok": True,
    }
    fa = filter_labels(filters, "fa")
    assert fa["locations"] == {"tehran": "تهران"}
    assert fa["seniority"] == {"senior": "ارشد"}
    assert fa["skills"]["unknown-skill"] == "unknown-skill"
    assert set(fa) == {"roles", "skills", "locations", "seniority"}
    assert filter_labels(filters, "en")["locations"] == {"tehran": "Tehran"}
    assert filter_labels({}, "fa") == {}


@pytest.mark.parametrize(
    ("header", "attr"),
    [
        ("سن", SensitiveAttribute.AGE),
        ("تاریخ تولد", SensitiveAttribute.BIRTH_DATE),
        ("Date_of_Birth", SensitiveAttribute.BIRTH_DATE),
        ("جنسیت", SensitiveAttribute.GENDER),
        ("Gender", SensitiveAttribute.GENDER),
        ("وضعیت تأهل", SensitiveAttribute.MARITAL_STATUS),
        ("مذهب", SensitiveAttribute.RELIGION),
        ("وضعیت نظام وظیفه", SensitiveAttribute.MILITARY_SERVICE),
        ("عکس", SensitiveAttribute.PHOTO),
        ("photo_url", SensitiveAttribute.PHOTO),
    ],
)
def test_sensitive_columns_are_detected(header: str, attr: SensitiveAttribute) -> None:
    assert detect_sensitive_column(header) == attr


@pytest.mark.parametrize(
    "header", ["نام", "ایمیل", "موبایل", "سابقه", "مهارت\u200cها", "City", "Skills", "Title"]
)
def test_ordinary_columns_are_not_sensitive(header: str) -> None:
    assert detect_sensitive_column(header) is None


@pytest.mark.parametrize(
    ("query", "attr"),
    [
        ("برنامه\u200cنویس خانم", SensitiveAttribute.GENDER),
        ("female backend developer", SensitiveAttribute.GENDER),
        ("حسابدار زیر ۳۰ سال", SensitiveAttribute.AGE),
        ("accountant under 30", SensitiveAttribute.AGE),
        ("۲۵ ساله", SensitiveAttribute.AGE),
        ("طراح بیست و پنج ساله", SensitiveAttribute.AGE),
        ("برنامه\u200cنویس ۳۰ ساله با ۵ سال سابقه", SensitiveAttribute.AGE),
        ("متاهل", SensitiveAttribute.MARITAL_STATUS),
        ("با کارت پایان خدمت", SensitiveAttribute.MILITARY_SERVICE),
        ("مسلمان", SensitiveAttribute.RELIGION),
        ("با عکس", SensitiveAttribute.PHOTO),
    ],
)
def test_sensitive_query_terms(query: str, attr: SensitiveAttribute) -> None:
    assert attr in detect_sensitive_terms(query)


@pytest.mark.parametrize(
    "query",
    [
        "برنامه\u200cنویس ارشد Go، تهران یا دورکار، ۵ سال سابقه، فین\u200cتک",
        "بیشتر از ۵ سال سابقه",
        "over 5 years experience",
        "over 5 years of experience in Kubernetes",
        "با توجه به تجربه دو ساله شما در طراحی محصول",
        "تجربه\u200cی یک ساله\u200cتان در Flutter",
        "سابقه\u200cی کاری ۶ ساله در فین\u200cتک",
        "دو ساله تجربه در React",
        "قرارداد یک ساله",
        "senior product manager",
        "مدیر محصول ارشد",
    ],
)
def test_ordinary_queries_are_not_sensitive(query: str) -> None:
    assert detect_sensitive_terms(query) == []


def test_sensitive_filter_keys() -> None:
    assert sensitive_filter_keys({"gender": "f", "city": "tehran", "Max_Age": 30}) == [
        "Max_Age",
        "gender",
    ]
