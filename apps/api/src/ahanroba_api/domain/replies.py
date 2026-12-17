from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any

from ahanroba_api.domain.enums import ReplyClass, TaskKind
from ahanroba_common.jalali import from_jalali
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
    if isinstance(jalali, str) and jalali.count("/") == 2:
        jy, jm, jd = (int(x) for x in jalali.split("/"))
        return from_jalali(jy, jm, max(1, jd))
    if isinstance(gregorian, str) and gregorian:
        return date.fromisoformat(gregorian)
    return None


@dataclass(frozen=True, slots=True)
class Classification:
    klass: ReplyClass
    confidence: float
    snooze_until: date | None = None
    return_date: date | None = None
    needs_review: bool = False
    source: str = "model"


def from_model(out: dict[str, Any]) -> Classification:
    return Classification(
        ReplyClass(str(out.get("class", "other"))),
        float(out.get("confidence", 0.5)),
        model_date(out.get("snooze_until"), out.get("snooze_until_jalali")),
        model_date(out.get("return_date"), out.get("return_date_jalali")),
    )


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
