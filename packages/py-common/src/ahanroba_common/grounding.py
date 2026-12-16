import json
import re
from typing import Any

from ahanroba_common.lexicon import Kind, concepts_of
from ahanroba_common.normalize import fold, to_latin_digits
from ahanroba_common.personalization import FLATTERY
from ahanroba_common.sensitive import detect_sensitive_terms

REASON_FIELDS = frozenset({"skills", "experience_years", "headline", "industries", "city"})
_NUMBER = re.compile(r"\d+")
# Anchored at the first digit so a long run of digits is scanned once.
_YEARS = re.compile(r"(?<!\d)(\d++)\s*\+?\s*(سال|years?|yrs?)", re.IGNORECASE)


def _present(record: dict[str, Any], key: str) -> bool:
    return record.get(key) not in (None, "", [])


def reason_problems(reason: dict[str, Any], record: dict[str, Any]) -> list[str]:
    text = str(reason.get("text") or "")
    ref = str(reason.get("ref") or "")
    folded = fold(text)
    years = {str(record["experience_years"])} if _present(record, "experience_years") else set()
    skills = set(record.get("skills") or [])
    return [
        *(["ref"] if ref not in REASON_FIELDS or not _present(record, ref) else []),
        *(f"number:{n}" for n in _NUMBER.findall(to_latin_digits(text)) if n not in years),
        *(f"skill:{c.key}" for c in concepts_of(text, Kind.SKILL) if c.key not in skills),
        *(f"flattery:{w}" for w in FLATTERY if fold(w) in folded),
        *(f"sensitive:{a}" for a in detect_sensitive_terms(text)),
    ]


def grounded_reasons(reasons: Any, record: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        r
        for r in reasons or []
        if isinstance(r, dict) and r.get("text") and not reason_problems(r, record)
    ]


def evidence_grounded(field: str, value: str, candidate: dict[str, Any]) -> bool:
    if not _present(candidate, field) or not value.strip():
        return False
    haystack = fold(to_latin_digits(json.dumps(candidate[field], ensure_ascii=False))).casefold()
    needle = fold(to_latin_digits(value)).casefold()
    if needle in haystack:
        return True
    words = [w.strip(",.;:()") for w in needle.split()]
    return any(len(w) > 1 and w in haystack for w in words)


def _covers(requirement: str, claimed: list[str]) -> bool:
    want = fold(requirement)
    return bool(want) and any(c and (want in c or c in want) for c in claimed)


def _skills_of(text: str) -> set[str]:
    return {c.key for c in concepts_of(text, Kind.SKILL)}


def _candidate_skills(candidate: dict[str, Any]) -> set[str]:
    listed = [str(s) for s in candidate.get("skills") or []]
    rest = {k: v for k, v in candidate.items() if k != "skills"}
    return (
        set(listed)
        | _skills_of(" ".join(listed))
        | _skills_of(json.dumps(rest, ensure_ascii=False))
    )


def _decided(requirement: str, candidate: dict[str, Any], have: set[str]) -> bool | None:
    checks: list[bool] = []
    years = _YEARS.search(to_latin_digits(requirement))
    if years:
        checks.append(int(candidate.get("experience_years") or 0) >= int(years.group(1)))
    wanted = _skills_of(requirement)
    if wanted:
        checks.append(wanted <= have)
    return all(checks) if checks else None


def _rule_evidence(requirement: str, candidate: dict[str, Any]) -> list[dict[str, str]]:
    listed = set(candidate.get("skills") or [])
    found = [
        {"requirement": requirement, "field": "skills", "value": key}
        for key in sorted(_skills_of(requirement) & listed)
    ]
    if _YEARS.search(to_latin_digits(requirement)) and _present(candidate, "experience_years"):
        found.append(
            {
                "requirement": requirement,
                "field": "experience_years",
                "value": str(candidate["experience_years"]),
            }
        )
    return found


def _assessment_reason_ok(reason: Any, candidate: dict[str, Any], have: set[str]) -> bool:
    if not isinstance(reason, dict) or not reason.get("text"):
        return False
    text = str(reason["text"])
    digits = set(_NUMBER.findall(to_latin_digits(json.dumps(candidate, ensure_ascii=False))))
    return (
        _present(candidate, str(reason.get("evidence_field")))
        and _skills_of(text) <= have
        and set(_NUMBER.findall(to_latin_digits(text))) <= digits
        and not detect_sensitive_terms(text)
    )


def settle_assessment(
    out: dict[str, Any], requirements: list[dict[str, Any]], candidate: dict[str, Any]
) -> dict[str, Any]:
    have = _candidate_skills(candidate)
    texts = [str(r.get("text") or "") for r in requirements]
    decided = {t: _decided(t, candidate, have) for t in texts if t}
    evidence = [
        e
        for e in out.get("evidence") or []
        if isinstance(e, dict)
        and evidence_grounded(str(e.get("field") or ""), str(e.get("value") or ""), candidate)
        and not any(
            verdict is False and _covers(t, [fold(str(e.get("requirement") or ""))])
            for t, verdict in decided.items()
        )
    ]
    claimed = [fold(str(e.get("requirement") or "")) for e in evidence]
    for text, verdict in decided.items():
        if verdict and not _covers(text, claimed):
            evidence.extend(_rule_evidence(text, candidate))
    reasons = [r for r in out.get("reasons") or [] if _assessment_reason_ok(r, candidate, have)]
    must = [str(r.get("text") or "") for r in requirements if r.get("kind", "must") == "must"]
    gaps = [
        m
        for m in must
        if m and (decided[m] is False or (decided[m] is None and not _covers(m, claimed)))
    ]
    return {"reasons": reasons, "gaps": gaps, "evidence": evidence}


def screen_plan(out: dict[str, Any]) -> dict[str, Any]:
    requirements: list[dict[str, Any]] = []
    rejected = [
        {"text": str(r.get("text") or ""), "reason": str(r.get("reason") or "")}
        for r in out.get("rejected_requirements") or []
        if isinstance(r, dict) and r.get("text")
    ]
    for r in out.get("requirements") or []:
        if not isinstance(r, dict) or not r.get("text"):
            continue
        hits = detect_sensitive_terms(str(r["text"]))
        if hits:
            rejected.append({"text": str(r["text"]), "reason": ", ".join(sorted(hits))})
        else:
            requirements.append(r)
    queries = [str(q) for q in out.get("queries") or [] if q and not detect_sensitive_terms(str(q))]
    return {"requirements": requirements, "queries": queries[:8], "rejected_requirements": rejected}
