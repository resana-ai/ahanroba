from datetime import date, datetime, timedelta

RESUME_BUCKETS = ("fresh", "recent", "aging", "stale", "none")
RESUME_DAYS = (182, 365, 730)
CONTACT_BUCKETS = ("d30", "d90", "d180", "d365", "older", "never")
CONTACT_DAYS = (30, 90, 180, 365)
QUIET_DAYS = 180
FIELDS = ("headline", "location", "skills", "experience", "resume", "contact")


def resume_edges(today: date) -> tuple[date, date, date]:
    fresh, recent, aging = (today - timedelta(days=days) for days in RESUME_DAYS)
    return fresh, recent, aging


def contact_edges(current: datetime) -> tuple[datetime, datetime, datetime, datetime]:
    d30, d90, d180, d365 = (current - timedelta(days=days) for days in CONTACT_DAYS)
    return d30, d90, d180, d365


def quiet_since(current: datetime) -> datetime:
    return current - timedelta(days=QUIET_DAYS)


def resume_bucket(resume_date: date | None, today: date) -> str:
    if resume_date is None:
        return "none"
    for name, edge in zip(RESUME_BUCKETS, resume_edges(today), strict=False):
        if resume_date >= edge:
            return name
    return "stale"


def contact_bucket(last: datetime | None, current: datetime) -> str:
    if last is None:
        return "never"
    for name, edge in zip(CONTACT_BUCKETS, contact_edges(current), strict=False):
        if last >= edge:
            return name
    return "older"


def is_quiet(last: datetime | None, current: datetime) -> bool:
    return last is None or last < quiet_since(current)


def share(part: int, total: int) -> float | None:
    return round(part / total, 4) if total else None


def ordered(counts: dict[str, int], order: tuple[str, ...], key: str) -> list[dict[str, object]]:
    return [{key: name, "records": int(counts.get(name, 0))} for name in order]
