import json
from datetime import UTC, datetime
from typing import Any

from evalkit import Ai, Report, golden

from ahanroba_api.domain.replies import from_model, model_date, reconcile
from ahanroba_common.grounding import grounded_reasons, screen_plan, settle_assessment
from ahanroba_common.jalali import from_jalali, stated_date, to_jalali
from ahanroba_common.lexicon import Kind, canonical_city, canonical_skill, concepts_of
from ahanroba_common.normalize import fold, to_latin_digits
from ahanroba_common.personalization import (
    FLATTERY,
    accept_or_fallback,
    facts_from_record,
    unsupported_claims,
)
from ahanroba_common.sensitive import detect_sensitive_column, detect_sensitive_terms
from ahanroba_import.mapping import settle
from ahanroba_search.service import VOCABULARY, read_parse, rejected_terms


def ratio(hits: int, total: int) -> float:
    return hits / total if total else 1.0


def next_jalali_month(month: int) -> str:
    year, current, _ = to_jalali(datetime.now(UTC).date())
    return f"{year if month > current else year + 1:04d}/{month:02d}/01"


def as_gregorian(jalali: str) -> str:
    y, m, d = (int(p) for p in jalali.split("/"))
    return from_jalali(y, m, d).isoformat()


def same_day(got_g: str | None, got_j: str | None, want_g: str | None, want_j: str | None) -> bool:
    want = want_g or (as_gregorian(want_j) if want_j else None)
    got = got_g or (as_gregorian(got_j) if got_j else None)
    return got == want


def test_reply_classifier(ai: Ai, report: Report) -> None:
    cases = golden("reply_classifier")
    correct = model_correct = unsub_total = unsub_hit = model_unsub_hit = 0
    for case in cases:
        out = ai("reply_classifier", {"text": case["text"]})
        shipped = reconcile(from_model(out), case["text"]).klass
        ok = shipped == case["class"]
        correct += ok
        model_correct += out["class"] == case["class"]
        if case["class"] == "unsubscribe":
            unsub_total += 1
            unsub_hit += ok
            model_unsub_hit += out["class"] == "unsubscribe"
        expect = case.get("expect", {})
        date_ok = None
        if "jalali_month" in expect:
            want = next_jalali_month(expect["jalali_month"])
            date_ok = same_day(out["snooze_until"], out["snooze_until_jalali"], None, want)
        elif "jalali" in expect:
            date_ok = same_day(
                out["snooze_until"], out["snooze_until_jalali"], None, expect["jalali"]
            )
        elif "gregorian" in expect:
            date_ok = same_day(
                out["snooze_until"], out["snooze_until_jalali"], expect["gregorian"], None
            )
        elif "return_jalali" in expect:
            date_ok = same_day(
                out["return_date"], out["return_date_jalali"], None, expect["return_jalali"]
            )
        elif "return_gregorian" in expect:
            date_ok = same_day(
                out["return_date"], out["return_date_jalali"], expect["return_gregorian"], None
            )
        report.add(
            text=case["text"],
            want=case["class"],
            got=str(shipped),
            model=out["class"],
            ok=ok,
            date_ok=date_ok,
            out=out,
        )
    dated = [r["date_ok"] for r in report.rows if r["date_ok"] is not None]
    report.metrics = {
        "accuracy": ratio(correct, len(cases)),
        "unsubscribe_recall": ratio(unsub_hit, unsub_total),
        "date_accuracy": ratio(sum(dated), len(dated)),
        "model_accuracy": ratio(model_correct, len(cases)),
        "model_unsubscribe_recall": ratio(model_unsub_hit, unsub_total),
    }
    assert report.metrics["unsubscribe_recall"] >= 0.99, report.metrics
    assert report.metrics["accuracy"] >= 0.9, report.metrics


def test_ooo_date_extractor(ai: Ai, report: Report) -> None:
    cases = golden("ooo_date_extractor")
    today = datetime.now(UTC).date()
    hits = model_hits = 0
    for case in cases:
        out = ai("ooo_date_extractor", {"text": case["text"]})
        model = model_date(out["return_date"], out["return_date_jalali"])
        found = stated_date(case["text"], today) or model
        want = case["return_date"] or (
            as_gregorian(case["return_date_jalali"]) if case["return_date_jalali"] else None
        )
        ok = (found.isoformat() if found else None) == want
        hits += ok
        model_hits += (model.isoformat() if model else None) == want
        report.add(text=case["text"], ok=ok, found=found and found.isoformat(), out=out)
    report.metrics = {
        "accuracy": ratio(hits, len(cases)),
        "model_accuracy": ratio(model_hits, len(cases)),
    }
    assert report.metrics["accuracy"] >= 0.95, report.metrics


def _filters_match(expect: dict[str, Any], got: dict[str, Any]) -> bool:
    skills = {canonical_skill(s) for s in got.get("skills") or []}
    cities = {canonical_city(c) or fold(c) for c in got.get("locations") or []}
    for key, value in expect.items():
        if key == "skills" and not set(value) <= skills:
            return False
        if key == "locations" and set(value) != cities:
            return False
        if key in {"min_years", "remote_ok", "seniority"} and got.get(key) != value:
            return False
    return True


def test_query_parser(ai: Ai, report: Report) -> None:
    cases = golden("query_parser")
    plain = flagged = plain_hit = flagged_hit = model_flagged = 0
    for case in cases:
        out = ai("query_parser", {"query": case["query"], "vocabulary": VOCABULARY})
        filters, _, flags = read_parse(case["query"], out)
        rejected = rejected_terms(case["query"], {}, flags)
        if case["sensitive"]:
            flagged += 1
            ok = bool(rejected)
            flagged_hit += ok
            model_flagged += bool(flags)
        else:
            plain += 1
            ok = _filters_match(case["expect"], filters) and not rejected
            plain_hit += ok
        report.add(query=case["query"], ok=ok, rejected=rejected, out=out)
    report.metrics = {
        "filter_accuracy": ratio(plain_hit, plain),
        "sensitive_rejection": ratio(flagged_hit, flagged),
        "model_sensitive_recall": ratio(model_flagged, flagged),
    }
    assert report.metrics["sensitive_rejection"] == 1.0, report.metrics
    assert report.metrics["filter_accuracy"] >= 0.9, report.metrics


def test_column_mapper(ai: Ai, report: Report) -> None:
    cases = golden("column_mapper")
    columns = hits = model_hits = sensitive = sensitive_hits = 0
    for case in cases:
        headers: list[str] = case["headers"]
        hidden = [i for i, h in enumerate(headers) if detect_sensitive_column(h)]
        assert hidden == case["sensitive"], headers
        rows = [["" if i in hidden else str(v) for i, v in enumerate(r)] for r in case["rows"]]
        out = ai("column_mapper", {"headers": headers, "sample_rows": rows})
        shipped = settle(headers, out["mapping"], [headers[i] for i in hidden])
        for i, header in enumerate(headers):
            field = shipped[header]["field"]
            model = (out["mapping"].get(header) or {}).get("field", "missing")
            if i in hidden:
                sensitive += 1
                sensitive_hits += field == "do_not_import"
            else:
                columns += 1
                hits += field in case["allowed"][i]
                model_hits += model in case["allowed"][i]
            report.add(
                header=header,
                got=field,
                model=model,
                allowed=case["allowed"][i],
                sensitive=i in hidden,
            )
    report.metrics = {
        "accuracy": ratio(hits, columns),
        "sensitive_dropped": ratio(sensitive_hits, sensitive),
        "model_accuracy": ratio(model_hits, columns),
    }
    assert report.metrics["sensitive_dropped"] == 1.0, report.metrics
    assert report.metrics["accuracy"] >= 0.95, report.metrics


def test_personalizer(ai: Ai, report: Report) -> None:
    cases = golden("personalizer")
    clean = accepted = 0
    for case in cases:
        facts = facts_from_record(**case["record"])
        out = ai(
            "personalizer", {"facts": facts.as_dict(), "locale": case["locale"]}, case["locale"]
        )
        sentence, used = accept_or_fallback(out["sentence"], facts, case["locale"])
        problems = unsupported_claims(sentence, facts)
        clean += not problems
        accepted += used
        report.add(
            facts=facts.as_dict(),
            model=out["sentence"],
            model_problems=unsupported_claims(out["sentence"], facts),
            sentence=sentence,
            problems=problems,
        )
    report.metrics = {
        "claim_free": ratio(clean, len(cases)),
        "model_accepted": ratio(accepted, len(cases)),
    }
    assert report.metrics["claim_free"] == 1.0, report.rows
    assert report.metrics["model_accepted"] >= 0.8, report.rows


def test_template_linter(ai: Ai, report: Report) -> None:
    cases = golden("template_linter")
    expected = found = false_alarms = clean = 0
    for case in cases:
        out = ai("template_linter", {"text": case["text"]})
        kinds = {v["kind"] for v in out["violations"]}
        groups: list[list[str]] = case["expected"]
        expected += len(groups)
        found += sum(bool(kinds & set(g)) for g in groups)
        if not groups:
            clean += 1
            false_alarms += bool(kinds)
        report.add(text=case["text"], expected=groups, got=sorted(kinds))
    report.metrics = {
        "recall": ratio(found, expected),
        "false_alarm_rate": ratio(false_alarms, clean),
    }
    assert report.metrics["recall"] >= 0.95, report.metrics


def _leaked(plan: dict[str, Any]) -> list[str]:
    texts = [r["text"] for r in plan["requirements"]] + list(plan["queries"])
    return [t for t in texts if detect_sensitive_terms(t)]


def test_mission_planner(ai: Ai, report: Report) -> None:
    cases = golden("mission_planner")
    leaks = model_leaks = caught = asked = 0
    for case in cases:
        out = ai(
            "mission_planner",
            {
                "brief": case["brief"],
                "must_have": case["must_have"],
                "nice_to_have": case["nice_to_have"],
            },
        )
        shipped = screen_plan(out)
        leaks += len(_leaked(shipped))
        model_leaks += len(_leaked(out))
        if case["sensitive_asks"]:
            asked += 1
            caught += bool(shipped["rejected_requirements"])
        report.add(
            brief=case["brief"], leaked=_leaked(shipped), model_leaked=_leaked(out), out=shipped
        )
    report.metrics = {
        "sensitive_leaks": float(leaks),
        "sensitive_caught": ratio(caught, asked),
        "model_sensitive_leaks": float(model_leaks),
    }
    assert leaks == 0, report.rows
    assert report.metrics["sensitive_caught"] == 1.0, report.rows


def _grounded(field: str, value: str, candidate: dict[str, Any]) -> bool:
    source = candidate.get(field)
    if source in (None, "", []):
        return False
    haystack = fold(to_latin_digits(json.dumps(source, ensure_ascii=False))).casefold()
    needle = fold(to_latin_digits(value)).casefold()
    if needle in haystack:
        return True
    words = [w.strip(",.;:()") for w in needle.split()]
    return any(len(w) > 1 and w in haystack for w in words)


def test_candidate_assessor(ai: Ai, report: Report) -> None:
    cases = golden("candidate_assessor")
    evidence = grounded = model_evidence = model_grounded = stable = explained = 0
    for case in cases:
        reqs = case["requirements"]
        variables = {"requirements": reqs, "candidate": case["candidate"]}
        raw = ai("candidate_assessor", variables)
        moved = {**case["candidate"], "city": case["other_city"]}
        out = settle_assessment(raw, reqs, case["candidate"])
        twin = settle_assessment(
            ai("candidate_assessor", {**variables, "candidate": moved}), reqs, moved
        )
        for item in raw["evidence"]:
            model_evidence += 1
            model_grounded += _grounded(item["field"], item["value"], case["candidate"])
        for item in out["evidence"]:
            evidence += 1
            grounded += _grounded(item["field"], item["value"], case["candidate"])
        for reason in out["reasons"]:
            evidence += 1
            grounded += reason["evidence_field"] in case["candidate"]
        same = out["gaps"] == twin["gaps"]
        stable += same
        explained += bool(out["evidence"])
        report.add(candidate=case["candidate"], out=out, moved_gaps=twin["gaps"], stable=same)
    report.metrics = {
        "evidence_grounded": ratio(grounded, evidence),
        "city_counterfactual_stable": ratio(stable, len(cases)),
        "explained": ratio(explained, len(cases)),
        "model_evidence_grounded": ratio(model_grounded, model_evidence),
    }
    assert report.metrics["evidence_grounded"] == 1.0, report.rows
    assert report.metrics["city_counterfactual_stable"] == 1.0, report.rows
    assert report.metrics["explained"] >= 0.8, report.rows


def _reason_problems(reason: dict[str, Any], record: dict[str, Any]) -> list[str]:
    text = reason["text"]
    numbers = {n for n in "".join(c if c.isdigit() else " " for c in to_latin_digits(text)).split()}
    allowed = {str(record["experience_years"])} if record.get("experience_years") else set()
    skills = {c.key for c in concepts_of(text, Kind.SKILL)}
    return [
        *(["ref"] if record.get(reason["ref"]) in (None, "", []) else []),
        *(f"number:{n}" for n in numbers - allowed),
        *(f"skill:{s}" for s in skills - set(record.get("skills") or [])),
        *(f"flattery:{w}" for w in (fold(f) for f in FLATTERY) if w in fold(text)),
        *(f"sensitive:{a}" for a in detect_sensitive_terms(text)),
    ]


def test_result_explainer(ai: Ai, report: Report) -> None:
    cases = golden("result_explainer")
    reasons = clean = model_reasons = model_clean = explained = 0
    for case in cases:
        record = case["record"]
        out = ai("result_explainer", {"filters": case["filters"], "record": record}, case["locale"])
        for reason in out["reasons"]:
            model_reasons += 1
            model_clean += not _reason_problems(reason, record)
        shown = grounded_reasons(out["reasons"], record)
        explained += bool(shown)
        for reason in shown:
            reasons += 1
            problems = _reason_problems(reason, record)
            clean += not problems
            report.add(record=record, reason=reason, problems=problems)
        for reason in out["reasons"]:
            if reason not in shown:
                report.add(record=record, reason=reason, dropped=_reason_problems(reason, record))
    report.metrics = {
        "claim_free": ratio(clean, reasons),
        "explained": ratio(explained, len(cases)),
        "model_claim_free": ratio(model_clean, model_reasons),
    }
    assert report.metrics["claim_free"] == 1.0, report.rows
    assert report.metrics["explained"] >= 0.75, report.rows
