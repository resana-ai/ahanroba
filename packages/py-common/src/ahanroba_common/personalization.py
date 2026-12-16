import re
from dataclasses import dataclass
from typing import Any

from ahanroba_common.lexicon import Kind, concepts_of, label
from ahanroba_common.normalize import fold, to_fa_digits, to_latin_digits
from ahanroba_common.sensitive import detect_sensitive_terms

FLATTERY = (
    "بی‌نظیر",
    "فوق‌العاده",
    "بی‌همتا",
    "نابغه",
    "بهترین",
    "amazing",
    "incredible",
    "rockstar",
    "ninja",
    "genius",
    "the best",
)
_NUMBER = re.compile(r"\d+")


@dataclass(frozen=True, slots=True)
class Facts:
    first_name: str | None
    headline: str | None
    skills: tuple[str, ...]
    experience_years: int | None
    recent_company: str | None
    city: str | None

    def as_dict(self) -> dict[str, Any]:
        return {
            "first_name": self.first_name,
            "headline": self.headline,
            "skills": list(self.skills),
            "experience_years": self.experience_years,
            "recent_company": self.recent_company,
            "city": self.city,
        }


def facts_from_record(
    *,
    name: str | None,
    headline: str | None,
    skills: list[str],
    experience_years: int | None,
    experiences: list[dict[str, Any]],
    city: str | None,
) -> Facts:
    first = name.split()[0] if name and name.strip() else None
    company = None
    current = [e for e in experiences if e.get("current")]
    if current:
        company = str(current[0].get("company") or "") or None
    elif experiences:
        company = str(experiences[0].get("company") or "") or None
    return Facts(first, headline, tuple(skills[:5]), experience_years, company, city)


def fallback_sentence(facts: Facts, locale: str = "en") -> str:
    skills = [label(Kind.SKILL, s, locale) for s in facts.skills[:2]]
    if not skills and not facts.headline:
        return ""
    if locale == "en":
        if facts.experience_years and skills:
            return f"Your {facts.experience_years} years with {' and '.join(skills)} caught our attention."
        return f"Your background in {' and '.join(skills) or facts.headline} caught our attention."
    if facts.experience_years and skills:
        return f"سابقه‌ی {to_fa_digits(facts.experience_years)} ساله‌ی شما در {' و '.join(skills)} توجه ما را جلب کرد."
    return f"سابقه‌ی شما در {' و '.join(skills) or facts.headline} توجه ما را جلب کرد."


def unsupported_claims(sentence: str, facts: Facts) -> list[str]:
    problems: list[str] = []
    folded = fold(sentence)
    scrubbed = sentence
    for literal in (facts.recent_company, facts.headline, facts.first_name, facts.city):
        if literal:
            scrubbed = scrubbed.replace(literal, " ")
    allowed_numbers = {str(facts.experience_years)} if facts.experience_years else set()
    problems.extend(
        f"number:{num}"
        for num in _NUMBER.findall(to_latin_digits(scrubbed))
        if num not in allowed_numbers
    )
    known_skills = set(facts.skills)
    problems.extend(
        f"skill:{concept.key}"
        for concept in concepts_of(scrubbed, Kind.SKILL)
        if concept.key not in known_skills
    )
    problems.extend(f"flattery:{w}" for w in FLATTERY if fold(w) in folded)
    problems.extend(f"sensitive:{a}" for a in detect_sensitive_terms(sentence))
    return problems


def accept_or_fallback(
    model_sentence: str | None, facts: Facts, locale: str = "en"
) -> tuple[str, bool]:
    if model_sentence and not unsupported_claims(model_sentence, facts):
        return model_sentence.strip(), True
    return fallback_sentence(facts, locale), False
