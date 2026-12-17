from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

TEHRAN = ZoneInfo("Asia/Tehran")
FRIDAY = 4


@dataclass(frozen=True, slots=True)
class SendWindow:
    start: time = time(9, 0)
    end: time = time(21, 0)
    closed_weekdays: frozenset[int] = frozenset({FRIDAY})
    holidays: frozenset[date] = field(default_factory=frozenset)
    tz: ZoneInfo = TEHRAN

    def is_open(self, at: datetime) -> bool:
        local = at.astimezone(self.tz)
        return (
            local.weekday() not in self.closed_weekdays
            and local.date() not in self.holidays
            and self.start <= local.time() < self.end
        )

    def next_open(self, after: datetime) -> datetime:
        local = after.astimezone(self.tz)
        for _ in range(60):
            day = local.date()
            if day not in self.holidays and local.weekday() not in self.closed_weekdays:
                if local.time() < self.start:
                    return datetime.combine(day, self.start, self.tz).astimezone(UTC)
                if local.time() < self.end:
                    return local.astimezone(UTC)
            local = datetime.combine(day + timedelta(days=1), self.start, self.tz)
        raise ValueError("no open send window in the next 60 days")

    def describe(self) -> dict[str, str]:
        return {
            "hours": f"{self.start:%H:%M}-{self.end:%H:%M}",
            "time_zone": str(self.tz),
            "closed_weekdays": ",".join(str(d) for d in sorted(self.closed_weekdays)),
            "skip_holidays": "true" if self.holidays else "false",
        }

    def contract(self, skip_holidays: bool) -> dict[str, object]:
        return {
            "hours": f"{self.start:%H:%M}-{self.end:%H:%M}",
            "time_zone": str(self.tz),
            "closed_weekdays": sorted(self.closed_weekdays),
            "skip_holidays": skip_holidays,
        }


def step_times(window: SendWindow, start: datetime, delays_days: Iterable[int]) -> list[datetime]:
    times: list[datetime] = []
    cursor = start
    for i, delay in enumerate(delays_days):
        candidate = cursor + timedelta(days=delay) if i else cursor
        cursor = window.next_open(candidate)
        times.append(cursor)
    return times


def stagger(window: SendWindow, start: datetime, count: int, daily_cap: int) -> list[datetime]:
    if daily_cap <= 0:
        raise ValueError("daily cap must be positive")
    first = window.next_open(start)
    out: list[datetime] = []
    day_start = first
    for i in range(count):
        if i and i % daily_cap == 0:
            next_day = (day_start.astimezone(window.tz) + timedelta(days=1)).replace(
                hour=window.start.hour, minute=window.start.minute, second=0, microsecond=0
            )
            day_start = window.next_open(next_day)
        out.append(day_start)
    return out


def warmup_cap(stage: int) -> int:
    ladder = (20, 50, 100, 200)
    return ladder[max(0, min(stage, len(ladder) - 1))]


FIXED_SOLAR_HOLIDAYS = (
    (1, 1),
    (1, 2),
    (1, 3),
    (1, 4),
    (1, 12),
    (1, 13),
    (3, 14),
    (3, 15),
    (11, 22),
    (12, 29),
)


def official_holidays(jalali_years: Iterable[int]) -> frozenset[date]:
    from ahanroba_common.jalali import from_jalali

    return frozenset(from_jalali(y, m, d) for y in jalali_years for m, d in FIXED_SOLAR_HOLIDAYS)
