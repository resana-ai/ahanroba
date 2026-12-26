from ahanroba_import.mapping import settle

HEADERS = ["نام و نام خانوادگی", "ایمیل", "شهر", "Skills", "جنسیت", "Notes about them", "Mobile"]


def test_model_choices_are_kept_and_gaps_filled_by_rules() -> None:
    mapping = settle(
        HEADERS,
        {
            "نام و نام خانوادگی": {"field": "full_name", "confidence": 0.9},
            "ايميل": {"field": "email", "confidence": 0.8},
            "Skills": {"field": "not_a_field", "confidence": 0.9},
            "جنسیت": {"field": "notes", "confidence": 0.9},
            "Mobile": {"field": "city", "confidence": 0.4},
        },
        ["جنسیت"],
    )
    assert {h: m["field"] for h, m in mapping.items()} == {
        "نام و نام خانوادگی": "full_name",
        "ایمیل": "email",
        "شهر": "do_not_import",
        "Skills": "skills",
        "جنسیت": "do_not_import",
        "Notes about them": "do_not_import",
        "Mobile": "city",
    }
    assert mapping["جنسیت"]["reason"] == "sensitive"
    assert mapping["Skills"]["reason"] == "rule"


def test_without_a_model_the_rules_map_everything_they_know() -> None:
    mapping = settle(HEADERS, {}, ["جنسیت"])
    assert {h: m["field"] for h, m in mapping.items()} == {
        "نام و نام خانوادگی": "full_name",
        "ایمیل": "email",
        "شهر": "city",
        "Skills": "skills",
        "جنسیت": "do_not_import",
        "Notes about them": "do_not_import",
        "Mobile": "phone",
    }
