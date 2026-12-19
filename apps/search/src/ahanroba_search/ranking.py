from collections.abc import Sequence
from typing import Any

from ahanroba_common.lexicon import Kind, label
from ahanroba_common.normalize import to_fa_digits
from ahanroba_search.analyzer import doc_roles
from ahanroba_search.filters import Filters
from ahanroba_search.index.base import Hit

RRF_K = 60


def rrf(*rankings: Sequence[Hit], k: int = RRF_K) -> list[Hit]:
    scores: dict[str, float] = {}
    for ranking in rankings:
        for rank, hit in enumerate(ranking, start=1):
            scores[hit.talent_id] = scores.get(hit.talent_id, 0.0) + 1.0 / (k + rank)
    return sorted((Hit(t, s) for t, s in scores.items()), key=lambda h: (-h.score, h.talent_id))


def _join(items: Sequence[str], locale: str) -> str:
    return (
        (" و " if locale == "fa" else " and ").join(items)
        if len(items) < 3
        else ("، " if locale == "fa" else ", ").join(items)
    )


def reasons_for(doc: dict[str, Any], filters: Filters, locale: str = "en") -> list[dict[str, str]]:
    out: list[dict[str, str]] = []
    matched = sorted(set(filters.skills) & set(doc.get("skills") or []))
    years = doc.get("experience_years")
    if matched:
        names = _join([label(Kind.SKILL, s, locale) for s in matched[:3]], locale)
        if years:
            text = (
                f"{to_fa_digits(years)} سال سابقه با {names}"
                if locale == "fa"
                else f"{years} years with {names}"
            )
        else:
            text = f"مهارت {names}" if locale == "fa" else f"Skilled in {names}"
        out.append({"text": text, "ref": "skills"})
    roles = sorted(set(filters.roles) & doc_roles(doc))
    if roles:
        names = _join([label(Kind.ROLE, r, locale) for r in roles], locale)
        out.append(
            {
                "text": f"سابقه‌ی {names}" if locale == "fa" else f"Worked as {names}",
                "ref": "experiences",
            }
        )
    industries = sorted(set(filters.industries) & set(doc.get("industries") or []))
    if industries:
        names = _join([label(Kind.INDUSTRY, i, locale) for i in industries], locale)
        out.append(
            {
                "text": f"سابقه در {names}" if locale == "fa" else f"Background in {names}",
                "ref": "industries",
            }
        )
    if filters.locations and doc.get("city") in filters.locations:
        city = label(Kind.CITY, doc["city"], locale)
        out.append(
            {"text": f"ساکن {city}" if locale == "fa" else f"Based in {city}", "ref": "city"}
        )
    elif filters.remote_ok and doc.get("remote_ok"):
        out.append(
            {
                "text": "آماده‌ی کار دورکاری" if locale == "fa" else "Open to remote work",
                "ref": "remote_ok",
            }
        )
    if filters.min_years and years and years >= filters.min_years and not matched:
        out.append(
            {
                "text": f"{to_fa_digits(years)} سال سابقه"
                if locale == "fa"
                else f"{years} years of experience",
                "ref": "experience_years",
            }
        )
    return out


def merge_reasons(
    first: list[dict[str, str]], second: list[dict[str, Any]]
) -> list[dict[str, str]]:
    seen = {r["text"] for r in first}
    merged = list(first)
    for r in second:
        text = str(r.get("text") or "").strip()
        if text and text not in seen:
            merged.append({"text": text, "ref": str(r.get("ref") or "")})
            seen.add(text)
    return merged[:4]
