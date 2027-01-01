from datetime import UTC, date, datetime, time, timedelta
from typing import cast

import pytest
from hypothesis import given
from hypothesis import strategies as st

from ahanroba_api.campaigns.lifecycle import link_set
from ahanroba_api.domain.audience import Candidate, channel_for, exclusion_reason, summarize
from ahanroba_api.domain.contactability import Verdict
from ahanroba_api.domain.enums import (
    CampaignGoal,
    Channel,
    ContactState,
    LawfulBasis,
    ReplyClass,
    Role,
    SourceType,
    TaskKind,
    TemplateKind,
)
from ahanroba_api.domain.personalization import (
    Facts,
    accept_or_fallback,
    fallback_sentence,
    unsupported_claims,
)
from ahanroba_api.domain.replies import (
    Classification,
    effects_for,
    from_model,
    has_unsubscribe_words,
    reconcile,
)
from ahanroba_api.domain.roles import Action, campaign_approvers, can
from ahanroba_api.domain.schedule import (
    TEHRAN,
    SendWindow,
    official_holidays,
    stagger,
    step_times,
    warmup_cap,
)
from ahanroba_api.domain.templates import DEFAULT_TEMPLATES, lint, provenance_sentence, render

WINDOW = SendWindow(holidays=official_holidays([1405, 1406]))
ALLOWED = Verdict(ContactState.ALLOWED, "lawful_basis")


def test_send_window_skips_friday_and_night() -> None:
    thursday_night = datetime(2026, 10, 1, 21, 30, tzinfo=TEHRAN)
    nxt = WINDOW.next_open(thursday_night).astimezone(TEHRAN)
    assert nxt.weekday() == 5
    assert nxt.time() == time(9, 0)


def test_send_window_skips_nowruz() -> None:
    nowruz_eve = datetime(2027, 3, 20, 22, 0, tzinfo=TEHRAN)
    nxt = WINDOW.next_open(nowruz_eve).astimezone(TEHRAN).date()
    assert nxt >= date(2027, 3, 25)
    assert nxt not in WINDOW.holidays


@given(
    st.datetimes(
        min_value=datetime(2026, 1, 1), max_value=datetime(2027, 12, 31), timezones=st.just(UTC)
    )
)
def test_next_open_is_always_open(at: datetime) -> None:
    nxt = WINDOW.next_open(at)
    assert nxt >= at
    assert WINDOW.is_open(nxt)


def test_steps_respect_gaps_and_window() -> None:
    start = datetime(2026, 10, 3, 10, 0, tzinfo=TEHRAN)
    times = step_times(WINDOW, start, [0, 3, 4])
    assert len(times) == 3
    assert all(WINDOW.is_open(t) for t in times)
    assert times[1] - times[0] >= timedelta(days=3)
    assert times[2] - times[1] >= timedelta(days=4)


def test_stagger_respects_daily_cap_and_warmup() -> None:
    start = datetime(2026, 10, 3, 10, 0, tzinfo=TEHRAN)
    slots = stagger(WINDOW, start, 45, warmup_cap(0))
    days = {s.astimezone(TEHRAN).date() for s in slots}
    assert len(days) == 3
    assert [warmup_cap(i) for i in range(5)] == [20, 50, 100, 200, 200]
    with pytest.raises(ValueError, match="positive"):
        stagger(WINDOW, start, 1, 0)


def test_default_templates_pass_lint() -> None:
    for (kind, channel, _), (subject, body) in DEFAULT_TEMPLATES.items():
        report = lint(body, channel=channel, kind=kind, subject=subject)
        assert report.passed, (kind, channel, report.as_dict())


def test_lint_requires_provenance_and_unsubscribe() -> None:
    report = lint("سلام {{first_name}}", channel=Channel.EMAIL, kind=TemplateKind.OUTREACH)
    violations = report.as_dict()["violations"]
    assert isinstance(violations, list)
    kinds = {v["kind"] for v in violations}
    assert {"missing_provenance_block", "missing_unsubscribe_block"} <= kinds
    assert not report.passed


def test_lint_flags_promises_pressure_and_sensitive_terms() -> None:
    body = "{{provenance}} {{unsubscribe_url}} استخدام تضمینی! فقط امروز. ترجیحاً آقا و مجرد"
    kinds = {
        v.kind for v in lint(body, channel=Channel.EMAIL, kind=TemplateKind.OUTREACH).violations
    }
    assert {"false_promise", "pressure", "sensitive"} <= kinds


def test_network_request_has_no_links_and_500_chars() -> None:
    report = lint(
        "x" * 501 + " https://evil.example",
        channel=Channel.EMAIL,
        kind=TemplateKind.NETWORK_REQUEST,
    )
    assert {v.kind for v in report.violations} == {"too_long", "external_link"}


def test_unknown_variables_fail() -> None:
    report = lint(
        "{{provenance}} {{unsubscribe_url}} {{salary}}",
        channel=Channel.EMAIL,
        kind=TemplateKind.OUTREACH,
    )
    assert [v.term for v in report.violations] == ["salary"]


def test_provenance_sentences() -> None:
    fa = provenance_sentence(
        SourceType.CV_UPLOAD, LawfulBasis.CANDIDATE_SUBMITTED, date(2025, 5, 1), "نگاره", "fa"
    )
    assert "۱۴۰۴" in fa
    assert "نگاره" in fa
    en = provenance_sentence(
        SourceType.ATS_EXPORT, LawfulBasis.APPLIED_TO_ORG, date(2025, 5, 1), "Negareh"
    )
    assert en == "You applied to Negareh in 2025."
    assert render("{{a}}-{{ b }}-{{c}}", {"a": "1", "b": "2"}) == "1-2-"


FACTS = Facts("Sara", "Backend developer", ("python", "django"), 6, "Digikala", "tehran")


def test_fact_locked_sentence_accepted() -> None:
    sentence = "Your 6 years with Python and Django at Digikala caught our attention."
    assert unsupported_claims(sentence, FACTS) == []
    assert accept_or_fallback(sentence, FACTS) == (sentence, True)
    persian = "سابقه‌ی ۶ ساله‌ی شما در Python و Django در Digikala توجه ما را جلب کرد."
    assert unsupported_claims(persian, FACTS) == []


def test_invented_facts_fall_back() -> None:
    sentence = "Your exceptional 10 years with Kubernetes"
    problems = unsupported_claims(sentence, FACTS)
    assert "number:10" in problems
    assert "skill:kubernetes" in problems
    text, used_model = accept_or_fallback(sentence, FACTS)
    assert not used_model
    assert text == fallback_sentence(FACTS)
    assert text == "Your 6 years with Python and Django caught our attention."
    persian = "۱۰ سال تجربه‌ی بی‌نظیر شما در Kubernetes"
    assert any(p.startswith("flattery:") for p in unsupported_claims(persian, FACTS))
    fa_text, _ = accept_or_fallback(persian, FACTS, "fa")
    assert "۶" in fa_text


def test_unsubscribe_words_override_the_model() -> None:
    model = Classification(ReplyClass.INTERESTED, 0.97)
    assert reconcile(model, "لطفا دیگر پیام ندهید").klass == ReplyClass.UNSUBSCRIBE
    assert reconcile(model, "please STOP").source == "rule"
    assert has_unsubscribe_words("حذفم کنید")
    assert has_unsubscribe_words("dige payam nadid lotfan")
    assert has_unsubscribe_words("Lotfan hazfam konid")
    assert not has_unsubscribe_words("خیلی ممنون، علاقه‌مندم")
    assert not has_unsubscribe_words("merci, payam shoma ro didam")


def test_model_output_becomes_a_classification() -> None:
    parsed = from_model(
        {
            "class": "not_now",
            "confidence": 0.8,
            "snooze_until": None,
            "snooze_until_jalali": "1405/10/01",
            "return_date": "2026-11-03",
        }
    )
    assert parsed.klass == ReplyClass.NOT_NOW
    assert parsed.confidence == 0.8
    assert parsed.snooze_until == date(2026, 12, 22)
    assert parsed.return_date == date(2026, 11, 3)
    assert from_model({}).klass == ReplyClass.OTHER


def test_low_confidence_goes_to_review() -> None:
    out = reconcile(Classification(ReplyClass.INTERESTED, 0.2), "شاید")
    assert out.needs_review
    assert out.klass == ReplyClass.OTHER
    assert reconcile(None, "؟").needs_review


def test_reply_effects() -> None:
    now = datetime(2026, 10, 1, 10, tzinfo=UTC)
    not_now = effects_for(
        Classification(ReplyClass.NOT_NOW, 0.9, snooze_until=date(2027, 1, 1)), now
    )
    assert not_now.stop_sequence
    assert not_now.snooze_until is not None
    assert not_now.snooze_until.date() == date(2027, 1, 1)
    assert not_now.task == TaskKind.REMINDER
    auto = effects_for(
        Classification(ReplyClass.AUTO_REPLY, 0.9, return_date=date(2026, 10, 9)), now
    )
    assert not auto.stop_sequence
    assert auto.shift_next_step_to == date(2026, 10, 9)
    unsub = effects_for(Classification(ReplyClass.UNSUBSCRIBE, 1.0), now)
    assert unsub.opt_out_all
    assert effects_for(Classification(ReplyClass.INTERESTED, 0.9), now).task == TaskKind.FOLLOW_UP


def test_audience_exclusions() -> None:
    allowed = Candidate("tal_1", {"email": ALLOWED})
    assert exclusion_reason(allowed, ["email"], CampaignGoal.OUTREACH) is None
    assert channel_for(allowed, ["sms", "email"], CampaignGoal.OUTREACH) == "email"
    stale = Candidate(
        "tal_2", {"email": Verdict(ContactState.RE_PERMISSION_ONLY, "stale_relationship")}
    )
    assert exclusion_reason(stale, ["email"], CampaignGoal.OUTREACH) == "re_permission_only"
    assert exclusion_reason(stale, ["email"], CampaignGoal.RE_PERMISSION) is None
    unsub = Candidate(
        "tal_3",
        {
            "email": Verdict(ContactState.BLOCKED, "unsubscribed"),
            "sms": Verdict(ContactState.BLOCKED, "no_contact_point"),
        },
    )
    assert exclusion_reason(unsub, ["email", "sms"], CampaignGoal.OUTREACH) == "unsubscribed"
    assert (
        exclusion_reason(
            Candidate("tal_4", {"email": ALLOWED}, off_limits=True),
            ["email"],
            CampaignGoal.OUTREACH,
        )
        == "off_limits"
    )
    assert (
        exclusion_reason(Candidate("tal_5", {"email": ALLOWED}), ["email"], CampaignGoal.NURTURE)
        == "not_eligible_for_goal"
    )
    assert (
        exclusion_reason(
            Candidate("tal_6", {"email": ALLOWED}, last_reply=ReplyClass.INTERESTED),
            ["email"],
            CampaignGoal.NURTURE,
        )
        is None
    )
    summary = summarize([None, "unsubscribed", "off_limits", None, "unsubscribed"])
    assert summary["included"] == 2
    assert summary["excluded"] == 3
    assert list(cast("dict[str, int]", summary["excluded_by_reason"])) == [
        "unsubscribed",
        "off_limits",
    ]


def test_role_matrix() -> None:
    assert can(Role.RECRUITER, Action.CAMPAIGNS)
    assert not can(Role.RECRUITER, Action.EXPORT)
    assert not can(Role.HIRING_MANAGER, Action.VIEW_CONTACTS)
    assert can(Role.VIEWER, Action.REPORTS_AGGREGATE)
    assert not can(None, Action.VIEW_RECORDS)
    assert not can("ghost", Action.VIEW_RECORDS)


def test_campaign_approvers() -> None:
    small = campaign_approvers(
        requester_id="usr_sara",
        requester_role=Role.RECRUITER,
        audience_size=40,
        admins=["usr_negar"],
    )
    assert small == ["usr_negar", "usr_sara"]
    large = campaign_approvers(
        requester_id="usr_sara",
        requester_role=Role.RECRUITER,
        audience_size=900,
        admins=["usr_negar"],
    )
    assert large == ["usr_negar"]
    admin = campaign_approvers(
        requester_id="usr_reza", requester_role=Role.ADMIN, audience_size=900, admins=["usr_negar"]
    )
    assert admin == ["usr_negar", "usr_reza"]


def test_preference_links_open_in_the_message_language() -> None:
    english = link_set("https://ahanroba.example/", "tok_1")
    assert english["preference_url"] == "https://ahanroba.example/p/tok_1"
    assert english["unsubscribe_url"] == (
        "https://ahanroba.example/api/v1/public/r/tok_1?a=unsubscribe"
    )
    persian = link_set("https://ahanroba.example", "tok_1", "fa")
    assert persian["preference_url"] == "https://ahanroba.example/fa/p/tok_1"
    assert persian["list_unsubscribe_url"] == english["list_unsubscribe_url"]
