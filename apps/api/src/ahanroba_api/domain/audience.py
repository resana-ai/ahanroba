from dataclasses import dataclass

from ahanroba_api.domain.contactability import Verdict
from ahanroba_api.domain.enums import CampaignGoal, ContactState, ReplyClass

EXCLUSION_REASONS = (
    "unsubscribed",
    "do_not_contact",
    "unknown_basis",
    "re_permission_only",
    "contacted_last_30_days",
    "off_limits",
    "kadr_active_pipeline",
    "no_contact_point",
    "network_only",
    "snoozed",
    "bounced",
    "not_eligible_for_goal",
    "already_enrolled",
)


KADR_CLOSED = frozenset({"rejected", "withdrawn"})


def in_kadr(application: str | None, status: str | None) -> bool:
    """Whether Kadr has this person: until it closes the application, outreach stays out of it."""
    return application is not None and status not in KADR_CLOSED


@dataclass(frozen=True, slots=True)
class Candidate:
    talent_id: str
    verdicts: dict[str, Verdict]
    off_limits: bool = False
    kadr_active: bool = False
    last_reply: ReplyClass | None = None
    already_enrolled: bool = False


_REASON_MAP = {
    "unsubscribed": "unsubscribed",
    "do_not_contact": "do_not_contact",
    "unknown_basis": "unknown_basis",
    "missing_provenance": "unknown_basis",
    "stale_relationship": "re_permission_only",
    "contacted_last_30_days": "contacted_last_30_days",
    "no_contact_point": "no_contact_point",
    "network_only": "network_only",
    "expired_consent": "unknown_basis",
    "snoozed": "snoozed",
    "bounced": "bounced",
    "archived": "contacted_last_30_days",
}
_PRIORITY = {reason: i for i, reason in enumerate(EXCLUSION_REASONS)}


def _best_channel(c: Candidate, channels: list[str], goal: CampaignGoal) -> str | None:
    for ch in channels:
        v = c.verdicts.get(ch)
        if v is None:
            continue
        if goal == CampaignGoal.RE_PERMISSION:
            if v.state == ContactState.RE_PERMISSION_ONLY or (
                v.state == ContactState.ALLOWED and v.reason == "lawful_basis"
            ):
                return ch
        elif v.state == ContactState.ALLOWED:
            return ch
    return None


def exclusion_reason(c: Candidate, channels: list[str], goal: CampaignGoal) -> str | None:
    if c.already_enrolled:
        return "already_enrolled"
    if c.off_limits:
        return "off_limits"
    if c.kadr_active:
        return "kadr_active_pipeline"
    if goal == CampaignGoal.NURTURE and c.last_reply != ReplyClass.INTERESTED:
        return "not_eligible_for_goal"
    if _best_channel(c, channels, goal) is not None:
        return None
    reasons = [
        _REASON_MAP.get(c.verdicts[ch].reason, "unknown_basis")
        for ch in channels
        if ch in c.verdicts
    ]
    if goal == CampaignGoal.RE_PERMISSION and not reasons:
        return "not_eligible_for_goal"
    if not reasons:
        return "no_contact_point"
    if "unsubscribed" in reasons:
        return "unsubscribed"
    return min(reasons, key=lambda r: _PRIORITY.get(r, 99))


def channel_for(c: Candidate, channels: list[str], goal: CampaignGoal) -> str | None:
    return _best_channel(c, channels, goal)


def summarize(reasons: list[str | None]) -> dict[str, object]:
    excluded: dict[str, int] = {}
    for r in reasons:
        if r is not None:
            excluded[r] = excluded.get(r, 0) + 1
    included = sum(1 for r in reasons if r is None)
    return {
        "included": included,
        "excluded": sum(excluded.values()),
        "excluded_by_reason": dict(
            sorted(excluded.items(), key=lambda kv: _PRIORITY.get(kv[0], 99))
        ),
    }
