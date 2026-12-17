from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

from ahanroba_api.domain.enums import (
    Channel,
    ContactState,
    LawfulBasis,
    PreferenceState,
    RecordStatus,
)

STALE_AFTER = timedelta(days=730)
_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
FREQUENCY_WINDOW = timedelta(days=30)
_RANK = {
    ContactState.ALLOWED: 0,
    ContactState.ONE_TO_ONE_ONLY: 1,
    ContactState.RE_PERMISSION_ONLY: 2,
    ContactState.BLOCKED: 3,
}
_SUBMITTED = frozenset(
    {LawfulBasis.APPLIED_TO_ORG, LawfulBasis.CANDIDATE_SUBMITTED, LawfulBasis.REFERRAL_WITH_CONSENT}
)


@dataclass(frozen=True, slots=True)
class BasisFact:
    basis: LawfulBasis
    collected_at: datetime | None
    network_only: bool = False
    consent_valid_until: datetime | None = None


@dataclass(frozen=True, slots=True)
class PreferenceFact:
    channel: Channel | None
    state: PreferenceState
    until: datetime | None = None
    at: datetime | None = None


@dataclass(frozen=True, slots=True)
class ContactabilityInput:
    channel: Channel
    status: RecordStatus
    has_contact: bool
    contact_bounced: bool
    bases: tuple[BasisFact, ...]
    last_interaction_at: datetime | None
    preferences: tuple[PreferenceFact, ...] = field(default_factory=tuple)
    suppressed: bool = False
    last_campaign_at: datetime | None = None
    frequency_window: timedelta = FREQUENCY_WINDOW


@dataclass(frozen=True, slots=True)
class Verdict:
    state: ContactState
    reason: str


def strictest(states: Iterable[ContactState]) -> ContactState:
    return max(states, key=_RANK.__getitem__, default=ContactState.BLOCKED)


def _consent_order(pref: PreferenceFact) -> tuple[datetime, bool]:
    return (pref.at or _EPOCH, pref.channel is not None)


def _preference_block(inp: ContactabilityInput, now: datetime) -> Verdict | None:
    applicable = [p for p in inp.preferences if p.channel in (None, inp.channel)]
    choices = [
        p for p in applicable if p.state in (PreferenceState.OPTED_IN, PreferenceState.OPTED_OUT)
    ]
    if choices and max(choices, key=_consent_order).state == PreferenceState.OPTED_OUT:
        return Verdict(ContactState.BLOCKED, "unsubscribed")
    if any(p.state == PreferenceState.SNOOZED and p.until and p.until > now for p in applicable):
        return Verdict(ContactState.BLOCKED, "snoozed")
    return None


def _basis_verdict(inp: ContactabilityInput, now: datetime) -> Verdict:
    consented = [
        b
        for b in inp.bases
        if b.basis == LawfulBasis.EXPLICIT_CONSENT
        and (b.consent_valid_until is None or b.consent_valid_until > now)
    ]
    if consented:
        return Verdict(ContactState.ALLOWED, "explicit_consent")
    if not inp.bases:
        return Verdict(ContactState.BLOCKED, "missing_provenance")
    if any(b.basis == LawfulBasis.UNKNOWN for b in inp.bases):
        return Verdict(ContactState.BLOCKED, "unknown_basis")
    submitted = [b for b in inp.bases if b.basis in _SUBMITTED]
    if not submitted:
        if any(b.network_only for b in inp.bases):
            return Verdict(ContactState.BLOCKED, "network_only")
        return Verdict(ContactState.BLOCKED, "expired_consent")
    anchors = [d for d in (inp.last_interaction_at, *(b.collected_at for b in submitted)) if d]
    latest = max(anchors) if anchors else None
    if latest is None or now - latest > STALE_AFTER:
        return Verdict(ContactState.RE_PERMISSION_ONLY, "stale_relationship")
    return Verdict(ContactState.ALLOWED, "lawful_basis")


def evaluate(inp: ContactabilityInput, now: datetime) -> Verdict:
    if inp.status == RecordStatus.DO_NOT_CONTACT:
        return Verdict(ContactState.BLOCKED, "do_not_contact")
    if not inp.has_contact:
        return Verdict(ContactState.BLOCKED, "no_contact_point")
    if inp.contact_bounced:
        return Verdict(ContactState.BLOCKED, "bounced")
    if inp.suppressed:
        return Verdict(ContactState.BLOCKED, "unsubscribed")
    if blocked := _preference_block(inp, now):
        return blocked
    verdict = _basis_verdict(inp, now)
    if verdict.state != ContactState.ALLOWED:
        return verdict
    if inp.status == RecordStatus.ARCHIVED:
        return Verdict(ContactState.ONE_TO_ONE_ONLY, "archived")
    if inp.last_campaign_at and now - inp.last_campaign_at < inp.frequency_window:
        return Verdict(ContactState.ONE_TO_ONE_ONLY, "contacted_last_30_days")
    return verdict


def allows_campaign(state: ContactState) -> bool:
    return state == ContactState.ALLOWED


def allows_one_to_one(state: ContactState) -> bool:
    return state in {ContactState.ALLOWED, ContactState.ONE_TO_ONE_ONLY}


def allows_re_permission(verdict: Verdict) -> bool:
    return verdict.state == ContactState.RE_PERMISSION_ONLY or (
        verdict.state == ContactState.ALLOWED and verdict.reason != "explicit_consent"
    )
