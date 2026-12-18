from typing import Any

import structlog

from ahanroba_common.normalize import fold
from ahanroba_common.platform import CoreError, CoreUnavailable, PlatformClient
from ahanroba_common.sensitive import detect_sensitive_column

log = structlog.get_logger()
TARGET_FIELDS = frozenset(
    {
        "full_name",
        "first_name",
        "last_name",
        "email",
        "phone",
        "headline",
        "city",
        "experience_years",
        "skills",
        "current_company",
        "industry",
        "resume_date",
        "linkedin_url",
        "notes",
        "remote_ok",
        "do_not_import",
    }
)
FALLBACK_SYNONYMS: dict[str, tuple[str, ...]] = {
    "full_name": ("نام و نام خانوادگی", "نام کامل", "full name", "name", "candidate name"),
    "first_name": ("نام", "first name"),
    "last_name": ("نام خانوادگی", "last name", "surname"),
    "email": ("ایمیل", "email", "e-mail"),
    "phone": ("موبایل", "تلفن همراه", "شماره تماس", "تلفن", "mobile", "phone"),
    "headline": ("عنوان شغلی", "سمت", "title", "job title", "position"),
    "city": ("شهر", "محل سکونت", "city", "location"),
    "experience_years": ("سابقه", "سال سابقه", "سابقه کار", "experience", "years of experience"),
    "skills": ("مهارت‌ها", "مهارت ها", "مهارت", "skills"),
    "current_company": ("شرکت فعلی", "محل کار", "company", "current company"),
    "industry": ("صنعت", "industry"),
    "resume_date": ("تاریخ رزومه", "تاریخ ارسال", "date", "applied at"),
    "linkedin_url": ("لینکدین", "linkedin"),
    "notes": ("یادداشت", "توضیحات", "notes"),
    "remote_ok": ("دورکاری", "remote"),
}


def fallback(headers: list[str]) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    used: set[str] = set()
    for header in headers:
        key = fold(header).strip()
        field = next(
            (
                f
                for f, names in FALLBACK_SYNONYMS.items()
                if f not in used and key in {fold(n) for n in names}
            ),
            None,
        )
        out[header] = {
            "field": field or "do_not_import",
            "confidence": 0.7 if field else 0.3,
            "reason": "rule" if field else "unknown",
        }
        if field:
            used.add(field)
    return out


def settle(
    headers: list[str], proposed: dict[str, Any], sensitive: list[str]
) -> dict[str, dict[str, Any]]:
    folded = {fold(str(k)).strip(): v for k, v in proposed.items()}
    chosen: dict[str, dict[str, Any]] = {}
    for header in headers:
        choice = proposed.get(header, folded.get(fold(header).strip()))
        if isinstance(choice, dict) and choice.get("field") in TARGET_FIELDS:
            chosen[header] = dict(choice)
    used = {c["field"] for c in chosen.values() if c["field"] != "do_not_import"}
    rules = fallback([h for h in headers if h not in chosen])
    mapping: dict[str, dict[str, Any]] = {}
    for header in headers:
        if header in sensitive:
            mapping[header] = {"field": "do_not_import", "confidence": 1.0, "reason": "sensitive"}
        elif header in chosen:
            mapping[header] = chosen[header]
        elif rules[header]["field"] not in used:
            mapping[header] = rules[header]
            used.add(rules[header]["field"])
        else:
            mapping[header] = {"field": "do_not_import", "confidence": 0.0, "reason": "unknown"}
    return mapping


async def propose(
    platform: PlatformClient, tenant_id: str, headers: list[str], sample_rows: list[list[Any]]
) -> dict[str, Any]:
    sensitive = [h for h in headers if detect_sensitive_column(h)]
    safe_rows = [
        [None if headers[i] in sensitive else v for i, v in enumerate(row[: len(headers)])]
        for row in sample_rows[:5]
    ]
    degraded = False
    proposed: dict[str, Any] = {}
    try:
        out, _ = await platform.chat_json(
            "prompts/ahanroba/column_mapper",
            {
                "headers": headers,
                "sample_rows": [[str(v) if v is not None else "" for v in r] for r in safe_rows],
            },
            org_id=tenant_id,
        )
        proposed = dict(out.get("mapping") or {})
    except CoreError, CoreUnavailable:
        log.warning("column_mapper_unavailable", tenant_id=tenant_id)
        degraded = True
    mapping = settle(headers, proposed, sensitive)
    return {"mapping": mapping, "sensitive_columns": sensitive, "degraded": degraded}


def preview(
    headers: list[str], rows: list[list[Any]], sensitive: list[str], limit: int = 20
) -> list[list[Any]]:
    hidden = {headers.index(h) for h in sensitive if h in headers}
    body = [
        [
            "—" if i in hidden else (str(v) if v is not None else "")
            for i, v in enumerate(row[: len(headers)])
        ]
        for row in rows[:limit]
    ]
    return [list(headers), *body]
