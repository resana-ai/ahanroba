import re
from typing import Any

from ahanroba_common.lexicon import BACKEND_SKILLS, Kind, concepts_of, semantic_tokens
from ahanroba_common.normalize import fold, to_latin_digits
from ahanroba_common.sensitive import detect_sensitive_terms

_NUMBER_WORDS = {
    "یک": 1,
    "دو": 2,
    "سه": 3,
    "چهار": 4,
    "پنج": 5,
    "شش": 6,
    "هفت": 7,
    "هشت": 8,
    "نه": 9,
    "ده": 10,
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
    "panj": 5,
    "se": 3,
    "char": 4,
    "shesh": 6,
    "haft": 7,
    "hasht": 8,
    "dah": 10,
}
# A count starts at the first digit or letter of its word and a word is at most 20 letters,
# so a long run of digits or letters is scanned once instead of once per character.
_YEARS_RE = re.compile(
    r"((?<!\d)\d++|(?<![a-z؀-ۿ])[a-z؀-ۿ]{1,20})\s*\+?\s*(?:سال|year|years|yr|yrs|sal|saal)\b"
)


def years_in(text: str) -> int | None:
    folded = to_latin_digits(fold(text))
    for m in _YEARS_RE.finditer(folded):
        raw = m.group(1)
        if raw.isdigit():
            value = int(raw)
        elif raw in _NUMBER_WORDS:
            value = _NUMBER_WORDS[raw]
        else:
            continue
        if 0 < value <= 40:
            return value
    return None


def parse_query(query: str) -> dict[str, Any]:
    concepts = concepts_of(query)
    skills = [c.key for c in concepts if c.kind == Kind.SKILL]
    roles = [c.key for c in concepts if c.kind == Kind.ROLE]
    if "software_engineer" in roles and set(skills) & BACKEND_SKILLS:
        roles = ["backend_engineer" if r == "software_engineer" else r for r in roles]
    seniority = next((c.key for c in concepts if c.kind == Kind.SENIORITY), None)
    filters: dict[str, Any] = {
        "roles": sorted(set(roles)),
        "seniority": seniority,
        "skills": sorted(set(skills)),
        "locations": sorted({c.key for c in concepts if c.kind == Kind.CITY}),
        "remote_ok": True if any(c.kind == Kind.REMOTE for c in concepts) else None,
        "min_years": years_in(query),
        "industries": sorted({c.key for c in concepts if c.kind == Kind.INDUSTRY}),
    }
    return {
        "filters": filters,
        "semantic_text": " ".join(semantic_tokens(query)),
        "sensitive": [str(a) for a in detect_sensitive_terms(query)],
    }
