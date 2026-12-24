from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from ahanroba_common.jalali import to_jalali
from resana_core.services.holidays import official_holidays


@dataclass(frozen=True, slots=True)
class Window:
    start: time
    end: time
    tz: ZoneInfo
    closed_weekdays: frozenset[int]
    holidays: frozenset[date]

    def is_open(self, at: datetime) -> bool:
        local = at.astimezone(self.tz)
        if local.weekday() in self.closed_weekdays or local.date() in self.holidays:
            return False
        return self.start <= local.time() < self.end

    def next_open(self, at: datetime) -> datetime:
        local = at.astimezone(self.tz)
        for _ in range(60):
            day = local.date()
            if day.weekday() not in self.closed_weekdays and day not in self.holidays:
                if local.time() < self.start:
                    return datetime.combine(day, self.start, self.tz)
                if local.time() < self.end:
                    return local
            local = datetime.combine(day + timedelta(days=1), self.start, self.tz)
        return local


def _parse_hours(value: str) -> tuple[time, time]:
    start, _, end = value.partition("-")
    sh, sm = (int(x) for x in start.strip().split(":"))
    eh, em = (int(x) for x in end.strip().split(":"))
    return time(sh, sm), time(eh, em)


def holiday_set(around: date, extra: set[date], removed: set[date]) -> frozenset[date]:
    jy = to_jalali(around)[0]
    days = {h.day for year in (jy, jy + 1) for h in official_holidays(year)}
    return frozenset((days | extra) - removed)


def from_payload(payload: dict[str, Any], default_tz: str, holidays: frozenset[date]) -> Window:
    start, end = _parse_hours(str(payload.get("hours") or "09:00-21:00"))
    closed = payload.get("closed_weekdays")
    if closed is None:
        closed = [4] if payload.get("skip_fridays", True) else []
    return Window(
        start=start,
        end=end,
        tz=ZoneInfo(str(payload.get("time_zone") or default_tz)),
        closed_weekdays=frozenset(int(d) for d in closed),
        holidays=holidays if payload.get("skip_holidays", True) else frozenset(),
    )
