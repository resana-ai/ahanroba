import re
from datetime import date

from ahanroba_common.normalize import to_fa_digits, to_latin_digits

JALALI_MONTHS_FA = (
    "فروردین",
    "اردیبهشت",
    "خرداد",
    "تیر",
    "مرداد",
    "شهریور",
    "مهر",
    "آبان",
    "آذر",
    "دی",
    "بهمن",
    "اسفند",
)
_G_DAYS_BEFORE_MONTH = (0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334)


def gregorian_to_jalali(gy: int, gm: int, gd: int) -> tuple[int, int, int]:
    gy2 = gy + 1 if gm > 2 else gy
    days = (
        355666
        + 365 * gy
        + (gy2 + 3) // 4
        - (gy2 + 99) // 100
        + (gy2 + 399) // 400
        + gd
        + _G_DAYS_BEFORE_MONTH[gm - 1]
    )
    jy = -1595 + 33 * (days // 12053)
    days %= 12053
    jy += 4 * (days // 1461)
    days %= 1461
    if days > 365:
        jy += (days - 1) // 365
        days = (days - 1) % 365
    if days < 186:
        return (jy, 1 + days // 31, 1 + days % 31)
    return (jy, 7 + (days - 186) // 30, 1 + (days - 186) % 30)


def jalali_to_gregorian(jy: int, jm: int, jd: int) -> tuple[int, int, int]:
    jy += 1595
    days = -355668 + 365 * jy + jy // 33 * 8 + (jy % 33 + 3) // 4 + jd
    days += (jm - 1) * 31 if jm < 7 else (jm - 7) * 30 + 186
    gy = 400 * (days // 146097)
    days %= 146097
    if days > 36524:
        days -= 1
        gy += 100 * (days // 36524)
        days %= 36524
        if days >= 365:
            days += 1
    gy += 4 * (days // 1461)
    days %= 1461
    if days > 365:
        gy += (days - 1) // 365
        days = (days - 1) % 365
    gd = days + 1
    leap = (gy % 4 == 0 and gy % 100 != 0) or gy % 400 == 0
    month_days = (31, 29 if leap else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)
    gm = 0
    while gm < 12 and gd > month_days[gm]:
        gd -= month_days[gm]
        gm += 1
    return (gy, gm + 1, gd)


def to_jalali(d: date) -> tuple[int, int, int]:
    return gregorian_to_jalali(d.year, d.month, d.day)


def from_jalali(jy: int, jm: int, jd: int) -> date:
    return date(*jalali_to_gregorian(jy, jm, jd))


def jalali_year(d: date) -> int:
    return to_jalali(d)[0]


def format_jalali(d: date, *, persian_digits: bool = True, long: bool = False) -> str:
    jy, jm, jd = to_jalali(d)
    text = f"{jd} {JALALI_MONTHS_FA[jm - 1]} {jy}" if long else f"{jy}/{jm:02d}/{jd:02d}"
    return to_fa_digits(text) if persian_digits else text


_DATE_RE = re.compile(
    "(?P<y>\\d{4})(?:\\s*[-/.]\\s*(?P<m>\\d{1,2})(?:\\s*[-/.]\\s*(?P<d>\\d{1,2}))?)?"
)


def parse_any_date(raw: str) -> date | None:
    m = _DATE_RE.search(to_latin_digits(raw))
    if not m:
        return None
    year = int(m["y"])
    month = int(m["m"]) if m["m"] else 1
    day = int(m["d"]) if m["d"] else 1
    try:
        if 1200 <= year < 1700:
            if not (1 <= month <= 12 and 1 <= day <= (31 if month <= 6 else 30)):
                return None
            return from_jalali(year, month, day)
        if 1900 <= year <= 2200:
            return date(year, month, day)
    except ValueError:
        return None
    return None


_EN_MONTHS = {
    name: i + 1
    for i, names in enumerate(
        (
            ("january", "jan"),
            ("february", "feb"),
            ("march", "mar"),
            ("april", "apr"),
            ("may",),
            ("june", "jun"),
            ("july", "jul"),
            ("august", "aug"),
            ("september", "sep", "sept"),
            ("october", "oct"),
            ("november", "nov"),
            ("december", "dec"),
        )
    )
    for name in names
}
_FA_MONTH = "|".join(JALALI_MONTHS_FA)
_EN_MONTH = "|".join(sorted(_EN_MONTHS, key=len, reverse=True))
_YEAR_FIRST = re.compile("(?<!\\d)(\\d{4})[-/.](\\d{1,2})[-/.](\\d{1,2})(?!\\d)")
_DAY_FIRST = re.compile("(?<!\\d)(\\d{1,2})[-/.](\\d{1,2})[-/.](\\d{4})(?!\\d)")
_FA_NAMED = re.compile(
    f"(?<!\\d)(\\d{{1,2}}|اول)\\s*(?:ام\\s*)?({_FA_MONTH})(?:\\s*(?:ماه\\s*)?(\\d{{4}}))?"
)
_EN_DAY_MONTH = re.compile(
    f"(?<![\\w\\d])(\\d{{1,2}})(?:st|nd|rd|th)?\\s+({_EN_MONTH})\\.?(?![a-z])(?:,?\\s+(\\d{{4}}))?",
    re.IGNORECASE,
)
_EN_MONTH_DAY = re.compile(
    f"(?<![a-z])({_EN_MONTH})\\.?\\s+(\\d{{1,2}})(?:st|nd|rd|th)?(?!\\d)(?:,?\\s+(\\d{{4}}))?",
    re.IGNORECASE,
)


def _numeric(year: int, month: int, day: int) -> date | None:
    try:
        if 1300 <= year < 1500:
            if not (1 <= month <= 12 and 1 <= day <= (31 if month <= 6 else 30)):
                return None
            return from_jalali(year, month, day)
        if 1900 <= year <= 2200:
            return date(year, month, day)
    except ValueError:
        return None
    return None


def _upcoming(year: int, month: int, day: int, today: date) -> date | None:
    first = _numeric(year, month, day)
    if first is not None and first >= today:
        return first
    return _numeric(year + 1, month, day)


def stated_date(text: str, today: date) -> date | None:
    plain = to_latin_digits(text)
    found: list[date] = []
    for y, m, d in _YEAR_FIRST.findall(plain):
        found.extend(x for x in [_numeric(int(y), int(m), int(d))] if x)
    for d, m, y in _DAY_FIRST.findall(plain):
        found.extend(x for x in [_numeric(int(y), int(m), int(d))] if x)
    jy_now = to_jalali(today)[0]
    for d, name, y in _FA_NAMED.findall(plain):
        day = 1 if d == "اول" else int(d)
        month = JALALI_MONTHS_FA.index(name) + 1
        hit = _numeric(int(y), month, day) if y else _upcoming(jy_now, month, day, today)
        found.extend(x for x in [hit] if x)
    years = [int(y) for _, _, y in _EN_DAY_MONTH.findall(plain) + _EN_MONTH_DAY.findall(plain) if y]
    named = [(int(d), name, y) for d, name, y in _EN_DAY_MONTH.findall(plain)]
    named += [(int(d), name, y) for name, d, y in _EN_MONTH_DAY.findall(plain)]
    for day, name, y in named:
        month = _EN_MONTHS[name.casefold()]
        year = int(y) if y else (max(years) if years else None)
        hit = (
            _numeric(year, month, day)
            if year is not None
            else _upcoming(today.year, month, day, today)
        )
        found.extend(x for x in [hit] if x)
    return max(found) if found else None
