from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime
from statistics import median
from typing import Any

from ahanroba_api.domain.enums import PoolStage, ReplyClass

REPLY_STAGES: dict[ReplyClass, PoolStage] = {
    ReplyClass.INTERESTED: PoolStage.INTERESTED,
    ReplyClass.NOT_NOW: PoolStage.NOT_NOW,
    ReplyClass.NOT_INTERESTED: PoolStage.NOT_A_FIT,
    ReplyClass.UNSUBSCRIBE: PoolStage.NOT_A_FIT,
    ReplyClass.OTHER: PoolStage.REPLIED,
}
EARLY = frozenset({PoolStage.NEW, PoolStage.CONTACTED})


def after_delivery(current: PoolStage) -> PoolStage | None:
    return PoolStage.CONTACTED if current == PoolStage.NEW else None


def after_reply(current: PoolStage, klass: ReplyClass, *, set_by_person: bool) -> PoolStage | None:
    """The stage a reply moves someone to, or None to stay.

    The latest reply states where the person stands, so it can move them back
    from interested to not now. Kadr owns people once they are handed off, a
    recruiter's "not a fit" outlasts the person's replies, and a reply that
    needs review only moves people who had not answered before.
    """
    target = REPLY_STAGES.get(klass)
    if target is None or target == current or current == PoolStage.HANDED_OFF:
        return None
    if current == PoolStage.NOT_A_FIT and set_by_person:
        return None
    if target == PoolStage.REPLIED and current not in EARLY:
        return None
    return target


FUNNEL = ("contacted", "replied", "interested", "handed_off")
_RANK = {
    PoolStage.CONTACTED: 1,
    PoolStage.REPLIED: 2,
    PoolStage.NOT_NOW: 2,
    PoolStage.INTERESTED: 3,
    PoolStage.HANDED_OFF: 4,
}


@dataclass(frozen=True, slots=True)
class StageChange:
    person: str
    to_stage: PoolStage
    reason: str
    at: datetime


@dataclass(slots=True)
class _Progress:
    rank: int = 0
    first: dict[int, datetime] = field(default_factory=dict)
    not_a_fit: bool = False


def _rate(part: int, whole: int) -> float | None:
    return round(part / whole, 3) if whole else None


def funnel(changes: Iterable[StageChange], added: int) -> dict[str, Any]:
    """How far people got through outreach, from their stage changes in a period.

    A person counts at every step up to the furthest one they reached, so a
    recruiter moving someone straight to interested also counts them as
    contacted and replied. Not now is an answer, and so is a not-a-fit that a
    reply set; a not-a-fit set by hand is counted on its own.
    """
    people: dict[str, _Progress] = {}
    for change in sorted(changes, key=lambda c: c.at):
        progress = people.setdefault(change.person, _Progress())
        rank = _RANK.get(change.to_stage, 0)
        if change.to_stage == PoolStage.NOT_A_FIT:
            progress.not_a_fit = True
            if change.reason.startswith("reply"):
                rank = 2
        for step in range(1, rank + 1):
            progress.first.setdefault(step, change.at)
        progress.rank = max(progress.rank, rank)
    reached = {
        name: sum(1 for p in people.values() if p.rank >= step)
        for step, name in enumerate(FUNNEL, 1)
    }

    def median_days(step: int) -> float | None:
        gaps = [
            (p.first[step] - p.first[1]).total_seconds() / 86400
            for p in people.values()
            if step in p.first and p.first[step] > p.first[1]
        ]
        return round(median(gaps), 1) if gaps else None

    return {
        "added": added,
        **reached,
        "not_a_fit": sum(1 for p in people.values() if p.not_a_fit),
        "reply_rate": _rate(reached["replied"], reached["contacted"]),
        "interest_rate": _rate(reached["interested"], reached["replied"]),
        "handoff_rate": _rate(reached["handed_off"], reached["interested"]),
        "median_days_to_reply": median_days(2),
        "median_days_to_interested": median_days(3),
    }
