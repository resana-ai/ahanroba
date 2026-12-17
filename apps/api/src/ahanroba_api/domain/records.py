from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any

from ahanroba_api.domain.enums import RecordStatus
from ahanroba_common.jalali import jalali_year
from ahanroba_common.normalize import fold, to_fa_digits

STALE_RESUME = timedelta(days=730)
_STATUS_RANK = {RecordStatus.ACTIVE: 0, RecordStatus.ARCHIVED: 1, RecordStatus.DO_NOT_CONTACT: 2}


def resume_age_label(resume_date: date | None, locale: str = "en") -> str | None:
    if resume_date is None:
        return None
    if locale == "en":
        return str(resume_date.year)
    return to_fa_digits(jalali_year(resume_date))


def freshness_warning(resume_date: date | None, today: date, locale: str = "en") -> str | None:
    if resume_date is None or today - resume_date <= STALE_RESUME:
        return None
    label = resume_age_label(resume_date, locale)
    if locale == "en":
        return f"CV from {label}; it may be out of date"
    return f"رزومه‌ی {label}؛ شاید قدیمی باشد"


def preferred_name(name_fa: str | None, name_en: str | None, locale: str = "en") -> str | None:
    return (name_fa or name_en) if locale == "fa" else (name_en or name_fa)


def display_initials(name: str | None) -> str:
    if not name:
        return "—"
    parts = [p for p in name.split() if p]
    return " ".join(f"{p[0]}." for p in parts[:2])


def stricter_status(a: RecordStatus, b: RecordStatus) -> RecordStatus:
    return a if _STATUS_RANK[a] >= _STATUS_RANK[b] else b


MERGE_FIELDS = (
    "name_fa",
    "name_en",
    "headline",
    "location",
    "remote_ok",
    "experience_years",
    "summary",
)


def _exp_key(e: dict[str, Any]) -> tuple[str, str]:
    return fold(str(e.get("title", ""))), fold(str(e.get("company", "")))


def merge_fields(
    survivor: dict[str, Any],
    other: dict[str, Any],
    *,
    survivor_resume: date | None,
    other_resume: date | None,
    choices: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    newer_other = bool(other_resume and (survivor_resume is None or other_resume > survivor_resume))
    merged = dict(survivor)
    for f in MERGE_FIELDS:
        pick = (choices or {}).get(f)
        if pick == "b" or (
            pick is None
            and (merged.get(f) in (None, "") or (newer_other and other.get(f) not in (None, "")))
        ):
            merged[f] = other.get(f, merged.get(f))
    merged["skills"] = sorted(set(survivor.get("skills") or []) | set(other.get("skills") or []))
    merged["industries"] = sorted(
        set(survivor.get("industries") or []) | set(other.get("industries") or [])
    )
    merged["companies"] = sorted(
        set(survivor.get("companies") or []) | set(other.get("companies") or [])
    )
    experiences = {_exp_key(e): e for e in (other.get("experiences") or [])}
    experiences.update({_exp_key(e): e for e in (survivor.get("experiences") or [])})
    merged["experiences"] = list(experiences.values())
    return merged


@dataclass(frozen=True, slots=True)
class RetentionPolicy:
    months: int = 24
    re_permission_lead_days: int = 60

    def retention_until(self, last_interaction: datetime) -> datetime:
        return last_interaction + timedelta(days=round(self.months * 30.44))

    def due_for_re_permission(self, retention_until: datetime, now: datetime) -> bool:
        return now <= retention_until <= now + timedelta(days=self.re_permission_lead_days)


def company_key(name: str) -> str:
    text = fold(name)
    for suffix in ("شرکت", "گروه", "co", "company", "inc", "ltd", "llc", "سهامی خاص", "سهامی عام"):
        text = text.replace(fold(suffix), " ")
    return " ".join(text.split())


def matches_off_limits(companies: list[str], entries: list[str]) -> str | None:
    keys = {company_key(e): e for e in entries if company_key(e)}
    for c in companies:
        ck = company_key(c)
        for k, original in keys.items():
            if ck and (ck == k or k in ck.split() or (len(k) > 3 and k in ck)):
                return original
    return None
