import pytest

from ahanroba_search.index.base import facet_counts
from ahanroba_search.service import experience_label


@pytest.mark.parametrize(
    ("bucket", "fa", "en"),
    [
        ("0-2", "۰ تا ۲ سال", "0–2 yrs"),
        ("3-5", "۳ تا ۵ سال", "3–5 yrs"),
        ("10+", "۱۰ سال و بیشتر", "10+ yrs"),
    ],
)
def test_experience_buckets_read_naturally(bucket: str, fa: str, en: str) -> None:
    assert experience_label(bucket, "fa") == fa
    assert experience_label(bucket, "en") == en


def test_facet_counts_bucket_experience_and_contactability() -> None:
    counts = facet_counts(
        [
            {"skills": ["go"], "city": "tehran", "experience_years": 4, "contactable": True},
            {"skills": ["go", "kafka"], "experience_years": 12, "contactable": False},
            {"skills": [], "experience_years": None},
        ]
    )
    assert counts["skills"] == {"go": 2, "kafka": 1}
    assert counts["experience"] == {"3-5": 1, "10+": 1}
    assert counts["contactable"] == {"yes": 1, "no": 2}
    assert counts["city"] == {"tehran": 1}
