import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any

from ahanroba_api.domain.enums import ReplyClass, TaskKind
from ahanroba_common.jalali import JALALI_MONTHS_FA, from_jalali, stated_date, to_jalali
from ahanroba_common.normalize import fold

UNSUBSCRIBE_WORDS = (
    "لغو",
    "لغو عضویت",
    "unsubscribe",
    "stop",
    "دیگر پیام",
    "پیام ندهید",
    "پیام نده",
    "حذف کنید",
    "حذفم کنید",
    "remove me",
    "opt out",
    "opt-out",
    "اسپم",
    "spam",
    "مزاحم نشوید",
    "payam nadid",
    "payam nadin",
    "payam nade",
    "payam nafrestid",
    "email nadid",
    "ersal nakonid",
    "hazfam konid",
    "laghv",
    "mozahem nashid",
)
DEFAULT_NOT_NOW = timedelta(days=90)
NOT_INTERESTED_QUIET = timedelta(days=365)
UNSUBSCRIBE_THRESHOLD = 0.35


def has_unsubscribe_words(text: str) -> bool:
    folded = fold(text)
    return any(fold(w) in folded for w in UNSUBSCRIBE_WORDS)


def model_date(gregorian: object, jalali: object) -> date | None:
    """Accept one exact calendar value. Conversion alone rolls invalid days forward."""
    if gregorian is not None and jalali is not None:
        return None
    if isinstance(jalali, str) and re.fullmatch(r"1[34][0-9]{2}/[0-9]{2}/[0-9]{2}", jalali):
        year, month, day = (int(part) for part in jalali.split("/"))
        if not (1 <= month <= 12 and 1 <= day <= 31):
            return None
        value = from_jalali(year, month, day)
        return value if to_jalali(value) == (year, month, day) else None
    if isinstance(gregorian, str) and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", gregorian):
        try:
            return date.fromisoformat(gregorian)
        except ValueError:
            return None
    return None


class UnclearDateError(ValueError):
    """Distinguish contradictory or invalid dates from an ordinary abstention."""


def date_field(out: dict[str, Any], field: str) -> date | None:
    gregorian, jalali = out.get(field), out.get(field + "_jalali")
    value = model_date(gregorian, jalali)
    if value is None and (gregorian is not None or jalali is not None):
        raise UnclearDateError
    return value


_PERSIAN_DATE = re.compile(
    r"(?<!\d)(\d{1,2}|اول)\s*(?:ام\s*)?("
    + "|".join(JALALI_MONTHS_FA)
    + r")(?:\s*ماه)?(?:\s*(\d{4}))?(?!\w)"
)
_RETURNS = re.compile(
    r"^(?:به (?:دفتر|شرکت|محل کار) )?(?:(?:باز|بر) ?می ?گردم|پاسخ می ?دهم|در دسترس هستم)\b"
)
_AWAY = re.compile(r"(?:در )?(?:مرخصی(?: زایمان)?|سفر)(?: هستم|م)|(?:در دسترس|پاسخگو) نیستم")
_NUMERIC_DATE = re.compile(
    r"(?<!\d)(?:\d{4}[-/.]\d{1,2}[-/.]\d{1,2}|\d{1,2}[-/.]\d{1,2}[-/.]\d{4})(?!\d)"
)


def _numeric_date(value: str) -> date:
    first, middle, last = re.split(r"[-/.]", value)
    year, day = (first, last) if len(first) == 4 else (last, first)
    if 1300 <= int(year) < 1500:
        found = model_date(None, f"{year}/{middle:0>2}/{day:0>2}")
    elif 1900 <= int(year) <= 2200:
        found = model_date(f"{year}-{middle:0>2}-{day:0>2}", None)
    else:
        found = None
    if found is None:
        raise UnclearDateError
    return found


def explicit_return(text: str, today: date) -> date | None:
    """A calendar mention in a signature or an invoice is not a return instruction."""
    plain = fold(text)
    named = list(_PERSIAN_DATE.finditer(plain))
    numeric = list(_NUMERIC_DATE.finditer(plain))
    if named:
        if len(named) != 1 or numeric:
            raise UnclearDateError
        match = named[0]
        day, name, year = match.groups()
        before = plain[: match.start()].strip()
        after = plain[match.end() :].strip(" ،")
        if not year or stated_date(f"{before} {after}", today) is not None:
            raise UnclearDateError
        if re.search(r"شاید|احتمال|معلوم نیست|ممکن است|[?؟]", plain):
            raise UnclearDateError
        until = re.search(r"\bتا(?: (?:روز|تاریخ))?$", before)
        absence = _AWAY.match(after) or _AWAY.search(before)
        if not _RETURNS.match(after) and not (until and absence):
            raise UnclearDateError
        month = JALALI_MONTHS_FA.index(name) + 1
        number = 1 if day == "اول" else int(day)
        result = model_date(None, f"{year}/{month:02d}/{number:02d}")
        if result is None:
            raise UnclearDateError
        return result

    if numeric:
        # The shared parser takes the latest date. Only use the end of an
        # explicit range, never the later of two competing return days.
        if len(numeric) > 2 or stated_date(_NUMERIC_DATE.sub(" ", plain), today) is not None:
            raise UnclearDateError
        end = _numeric_date(numeric[-1].group())
        if len(numeric) == 2:
            start, stop = numeric
            connector = plain[start.end() : stop.start()].strip()
            if connector not in {"to", "until", "تا"} or _numeric_date(start.group()) > end:
                raise UnclearDateError
        return end
    return stated_date(text, today)


@dataclass(frozen=True, slots=True)
class Classification:
    klass: ReplyClass
    confidence: float
    snooze_until: date | None = None
    return_date: date | None = None
    needs_review: bool = False
    source: str = "model"


def from_model(out: dict[str, Any]) -> Classification:
    klass = ReplyClass(str(out.get("class", "other")))
    confidence = float(out.get("confidence", 0.5))
    if klass == ReplyClass.UNSUBSCRIBE:
        return Classification(klass, confidence)
    try:
        snooze = date_field(out, "snooze_until")
        returned = date_field(out, "return_date")
    except UnclearDateError:
        # An invalid snooze must not become the default three-month delay.
        review = ReplyClass.AUTO_REPLY if klass == ReplyClass.AUTO_REPLY else ReplyClass.OTHER
        return Classification(review, confidence, needs_review=True)
    return Classification(klass, confidence, snooze, returned)


def reconcile(model: Classification | None, text: str) -> Classification:
    if has_unsubscribe_words(text):
        return Classification(ReplyClass.UNSUBSCRIBE, 1.0, source="rule")
    if model is None:
        return Classification(ReplyClass.OTHER, 0.0, needs_review=True, source="fallback")
    if model.klass != ReplyClass.UNSUBSCRIBE and model.confidence < UNSUBSCRIBE_THRESHOLD:
        return Classification(ReplyClass.OTHER, model.confidence, needs_review=True, source="model")
    return model


@dataclass(frozen=True, slots=True)
class Effects:
    stop_sequence: bool
    opt_out_all: bool
    snooze_until: datetime | None
    task: TaskKind | None
    shift_next_step_to: date | None


def effects_for(c: Classification, now: datetime) -> Effects:
    if c.klass == ReplyClass.UNSUBSCRIBE:
        return Effects(True, True, None, None, None)
    if c.klass == ReplyClass.INTERESTED:
        return Effects(True, False, None, TaskKind.FOLLOW_UP, None)
    if c.klass == ReplyClass.NOT_NOW:
        until = (
            datetime.combine(c.snooze_until, now.timetz())
            if c.snooze_until
            else now + DEFAULT_NOT_NOW
        )
        return Effects(True, False, until, TaskKind.REMINDER, None)
    if c.klass == ReplyClass.NOT_INTERESTED:
        return Effects(True, False, now + NOT_INTERESTED_QUIET, None, None)
    if c.klass == ReplyClass.AUTO_REPLY:
        return Effects(False, False, None, None, c.return_date)
    return Effects(True, False, None, TaskKind.FOLLOW_UP, None)


ONE_TAP = {
    "interested": ReplyClass.INTERESTED,
    "not_now": ReplyClass.NOT_NOW,
    "unsubscribe": ReplyClass.UNSUBSCRIBE,
}
