from dataclasses import replace
from datetime import UTC, datetime, timedelta
from typing import Any

from hypothesis import given
from hypothesis import strategies as st

from ahanroba_api.domain.contactability import (
    BasisFact,
    ContactabilityInput,
    PreferenceFact,
    allows_campaign,
    allows_one_to_one,
    allows_re_permission,
    evaluate,
    strictest,
)
from ahanroba_api.domain.enums import (
    Channel,
    ContactState,
    LawfulBasis,
    PreferenceState,
    RecordStatus,
)

NOW = datetime(2026, 10, 1, 9, 0, tzinfo=UTC)


BASE = ContactabilityInput(
    channel=Channel.EMAIL,
    status=RecordStatus.ACTIVE,
    has_contact=True,
    contact_bounced=False,
    bases=(BasisFact(LawfulBasis.APPLIED_TO_ORG, NOW - timedelta(days=100)),),
    last_interaction_at=NOW - timedelta(days=100),
)


def make(**overrides: Any) -> ContactabilityInput:
    return replace(BASE, **overrides)


def test_recent_application_is_allowed() -> None:
    verdict = evaluate(make(), NOW)
    assert verdict.state == ContactState.ALLOWED
    assert verdict.reason == "lawful_basis"


def test_stale_relationship_needs_re_permission() -> None:
    old = NOW - timedelta(days=731)
    verdict = evaluate(
        make(bases=(BasisFact(LawfulBasis.APPLIED_TO_ORG, old),), last_interaction_at=old), NOW
    )
    assert verdict == evaluate(
        make(bases=(BasisFact(LawfulBasis.CANDIDATE_SUBMITTED, old),), last_interaction_at=old), NOW
    )
    assert verdict.state == ContactState.RE_PERMISSION_ONLY
    assert verdict.reason == "stale_relationship"
    assert allows_re_permission(verdict)
    assert not allows_campaign(verdict.state)


def test_a_reply_refreshes_the_relationship() -> None:
    old = NOW - timedelta(days=900)
    verdict = evaluate(
        make(
            bases=(BasisFact(LawfulBasis.APPLIED_TO_ORG, old),),
            last_interaction_at=NOW - timedelta(days=3),
        ),
        NOW,
    )
    assert verdict.state == ContactState.ALLOWED


def test_unknown_basis_is_blocked_even_with_a_contact() -> None:
    verdict = evaluate(make(bases=(BasisFact(LawfulBasis.UNKNOWN, NOW),)), NOW)
    assert verdict.state == ContactState.BLOCKED
    assert verdict.reason == "unknown_basis"


def test_missing_provenance_is_blocked() -> None:
    assert evaluate(make(bases=()), NOW).reason == "missing_provenance"


def test_explicit_consent_wins_until_it_expires() -> None:
    consent = BasisFact(
        LawfulBasis.EXPLICIT_CONSENT,
        NOW - timedelta(days=1500),
        consent_valid_until=NOW + timedelta(days=10),
    )
    assert (
        evaluate(make(bases=(consent,), last_interaction_at=None), NOW).reason == "explicit_consent"
    )
    expired = BasisFact(
        LawfulBasis.EXPLICIT_CONSENT,
        NOW - timedelta(days=1500),
        consent_valid_until=NOW - timedelta(days=1),
    )
    assert (
        evaluate(make(bases=(expired,), last_interaction_at=None), NOW).state
        == ContactState.BLOCKED
    )


def test_frequency_cap_limits_to_one_to_one() -> None:
    verdict = evaluate(make(last_campaign_at=NOW - timedelta(days=12)), NOW)
    assert verdict.state == ContactState.ONE_TO_ONE_ONLY
    assert verdict.reason == "contacted_last_30_days"
    assert allows_one_to_one(verdict.state)
    assert (
        evaluate(make(last_campaign_at=NOW - timedelta(days=31)), NOW).state == ContactState.ALLOWED
    )


def test_archived_records_are_one_to_one_only() -> None:
    assert evaluate(make(status=RecordStatus.ARCHIVED), NOW).reason == "archived"


def test_blocks_in_priority_order() -> None:
    assert (
        evaluate(make(status=RecordStatus.DO_NOT_CONTACT, suppressed=True), NOW).reason
        == "do_not_contact"
    )
    assert evaluate(make(has_contact=False), NOW).reason == "no_contact_point"
    assert evaluate(make(contact_bounced=True), NOW).reason == "bounced"
    assert evaluate(make(suppressed=True), NOW).reason == "unsubscribed"


def test_channel_specific_opt_out() -> None:
    prefs = (PreferenceFact(Channel.SMS, PreferenceState.OPTED_OUT),)
    assert evaluate(make(preferences=prefs), NOW).state == ContactState.ALLOWED
    assert evaluate(make(channel=Channel.SMS, preferences=prefs), NOW).reason == "unsubscribed"
    assert (
        evaluate(make(preferences=(PreferenceFact(None, PreferenceState.OPTED_OUT),)), NOW).reason
        == "unsubscribed"
    )


def test_snooze_blocks_until_the_date_the_person_chose() -> None:
    prefs = (PreferenceFact(None, PreferenceState.SNOOZED, NOW + timedelta(days=30)),)
    assert evaluate(make(preferences=prefs), NOW).reason == "snoozed"
    assert evaluate(make(preferences=prefs), NOW + timedelta(days=31)).state == ContactState.ALLOWED


def test_strictest_state() -> None:
    assert (
        strictest([ContactState.ALLOWED, ContactState.RE_PERMISSION_ONLY])
        == ContactState.RE_PERMISSION_ONLY
    )
    assert strictest([]) == ContactState.BLOCKED


bases = st.sampled_from(list(LawfulBasis))
days = st.integers(min_value=0, max_value=3000)


@given(
    basis=bases,
    collected=days,
    interaction=st.one_of(st.none(), days),
    campaign=st.one_of(st.none(), days),
    status=st.sampled_from(list(RecordStatus)),
    suppressed=st.booleans(),
)
def test_invariants(
    basis: LawfulBasis,
    collected: int,
    interaction: int | None,
    campaign: int | None,
    status: RecordStatus,
    suppressed: bool,
) -> None:
    inp = make(
        bases=(BasisFact(basis, NOW - timedelta(days=collected)),),
        last_interaction_at=None if interaction is None else NOW - timedelta(days=interaction),
        last_campaign_at=None if campaign is None else NOW - timedelta(days=campaign),
        status=status,
        suppressed=suppressed,
    )
    verdict = evaluate(inp, NOW)
    if suppressed or status == RecordStatus.DO_NOT_CONTACT or basis == LawfulBasis.UNKNOWN:
        assert verdict.state == ContactState.BLOCKED
    if verdict.state == ContactState.ALLOWED:
        assert campaign is None or campaign >= 30
        assert status == RecordStatus.ACTIVE


def test_opt_out_dominates_an_earlier_snooze() -> None:
    prefs = (
        PreferenceFact(
            None, PreferenceState.SNOOZED, NOW + timedelta(days=90), NOW - timedelta(minutes=5)
        ),
        PreferenceFact(Channel.EMAIL, PreferenceState.OPTED_OUT, None, NOW - timedelta(minutes=1)),
    )
    assert evaluate(make(preferences=prefs), NOW).reason == "unsubscribed"


def test_latest_consent_choice_wins() -> None:
    out_then_in = (
        PreferenceFact(None, PreferenceState.OPTED_OUT, None, NOW - timedelta(days=10)),
        PreferenceFact(Channel.EMAIL, PreferenceState.OPTED_IN, None, NOW - timedelta(days=1)),
    )
    assert evaluate(make(preferences=out_then_in), NOW).state == ContactState.ALLOWED
    assert (
        evaluate(make(channel=Channel.SMS, preferences=out_then_in), NOW).reason == "unsubscribed"
    )
    in_then_out = (
        PreferenceFact(Channel.EMAIL, PreferenceState.OPTED_IN, None, NOW - timedelta(days=10)),
        PreferenceFact(None, PreferenceState.OPTED_OUT, None, NOW - timedelta(days=1)),
    )
    assert evaluate(make(preferences=in_then_out), NOW).reason == "unsubscribed"
