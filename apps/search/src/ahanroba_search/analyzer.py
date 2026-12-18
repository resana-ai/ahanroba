from collections.abc import Iterable
from typing import Any

from ahanroba_common.lexicon import Kind, label, semantic_tokens
from ahanroba_common.normalize import fold

STOPWORDS = frozenset(
    fold(w)
    for w in (
        "و",
        "در",
        "با",
        "به",
        "از",
        "که",
        "را",
        "برای",
        "این",
        "آن",
        "یا",
        "تا",
        "هم",
        "یک",
        "می",
        "ی",
        "است",
        "دنبال",
        "کسی",
        "نفر",
        "میخواهم",
        "میخوام",
        "بلد",
        "the",
        "a",
        "an",
        "and",
        "or",
        "with",
        "in",
        "for",
        "of",
        "to",
        "who",
        "someone",
        "looking",
    )
)


def analyze(text: str | None) -> list[str]:
    if not text:
        return []
    return [t for t in semantic_tokens(text) if t not in STOPWORDS and (len(t) > 1 or t.isdigit())]


def concept_terms(kind: Kind, keys: Iterable[str]) -> list[str]:
    return [f"{kind}:{k}" for k in keys if k]


def doc_terms(doc: dict[str, Any]) -> list[str]:
    titles = " ".join(str(e.get("title") or "") for e in doc.get("experiences") or [])
    terms = analyze(" ".join(filter(None, [doc.get("headline"), titles, doc.get("text")])))
    terms += concept_terms(Kind.SKILL, doc.get("skills") or [])
    terms += concept_terms(Kind.INDUSTRY, doc.get("industries") or [])
    if doc.get("city"):
        terms.append(f"{Kind.CITY}:{doc['city']}")
    return terms


def vector_text(doc: dict[str, Any]) -> str:
    skills = " ".join(label(Kind.SKILL, s) for s in doc.get("skills") or [])
    titles = " ".join(str(e.get("title") or "") for e in doc.get("experiences") or [])
    industries = " ".join(label(Kind.INDUSTRY, i) for i in doc.get("industries") or [])
    return " ".join(
        filter(
            None, [doc.get("headline"), skills, titles, industries, (doc.get("text") or "")[:1500]]
        )
    )


def doc_roles(doc: dict[str, Any]) -> set[str]:
    titles = " ".join(str(e.get("title") or "") for e in doc.get("experiences") or [])
    tokens = semantic_tokens(f"{doc.get('headline') or ''} {titles}")
    return {t.split(":", 1)[1] for t in tokens if t.startswith(f"{Kind.ROLE}:")}
