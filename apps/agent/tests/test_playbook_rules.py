import ast
from pathlib import Path

from ahanroba_agent.playbook import _cost, _requirements, draft_message, resumable

SOURCE = Path(__file__).resolve().parents[1] / "src" / "ahanroba_agent"
ALLOWED_PATHS = {
    "/internal/v1/missions",
    "/internal/v1/missions/{}",
    "/internal/v1/missions/{}/finalize",
    "/internal/v1/missions/{}/shortlist",
    "/internal/v1/search",
    "/internal/v1/talent/screen",
}
ALLOWED_PLATFORM = {
    "aclose",
    "agent_ledger",
    "chat_json",
    "create_approval",
    "embeddings",
    "match_score",
    "org",
    "start_agent_run",
    "update_agent_run",
}


def _modules() -> list[ast.Module]:
    return [ast.parse(p.read_text(encoding="utf-8")) for p in SOURCE.rglob("*.py")]


def _paths(tree: ast.Module) -> set[str]:
    found: set[str] = set()
    parts = {
        id(v) for node in ast.walk(tree) if isinstance(node, ast.JoinedStr) for v in node.values
    }
    for node in ast.walk(tree):
        if id(node) in parts:
            continue
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            if node.value.startswith("/internal/v1/"):
                found.add(node.value)
        elif isinstance(node, ast.JoinedStr):
            text = "".join(
                v.value if isinstance(v, ast.Constant) and isinstance(v.value, str) else "{}"
                for v in node.values
            )
            if text.startswith("/internal/v1/"):
                found.add(text)
    return found


def _platform_calls(tree: ast.Module) -> set[str]:
    return {
        node.attr
        for node in ast.walk(tree)
        if isinstance(node, ast.Attribute)
        and isinstance(node.value, ast.Attribute)
        and node.value.attr == "platform"
    }


def test_agent_only_reads_searches_and_drafts() -> None:
    paths = set().union(*(_paths(t) for t in _modules()))
    calls = set().union(*(_platform_calls(t) for t in _modules()))
    assert paths <= ALLOWED_PATHS, paths - ALLOWED_PATHS
    assert calls <= ALLOWED_PLATFORM, calls - ALLOWED_PLATFORM
    assert not {c for c in calls if any(w in c for w in ("send", "enroll", "sequence", "message"))}


def test_sensitive_requirements_are_dropped_before_matching() -> None:
    must, nice, kept = _requirements(
        {
            "requirements": [
                {"kind": "must", "text": "۵ سال تجربه‌ی Go در سیستم‌های پرداخت"},
                {"kind": "must", "text": "فقط آقا و مجرد"},
                {"kind": "nice", "text": "آشنایی با Kubernetes"},
                {"kind": "nice", "text": "زیر ۳۰ سال"},
                {"kind": "must", "text": ""},
                {"text": "PostgreSQL"},
            ]
        }
    )
    assert must == ["۵ سال تجربه‌ی Go در سیستم‌های پرداخت", "PostgreSQL"]
    assert nice == ["آشنایی با Kubernetes"]
    assert len(kept) == 3


def test_requirements_tolerate_an_empty_plan() -> None:
    assert _requirements({}) == ([], [], [])
    assert _requirements({"requirements": None}) == ([], [], [])


def test_cost_reads_the_gateway_usage_amount() -> None:
    assert _cost({"cost": {"amount": 1250, "currency": "IRR"}}) == 1250
    assert _cost({"cost": None}) == 0
    assert _cost({}) == 0


def test_drafts_are_written_in_the_mission_language() -> None:
    sentence = "Your 6 years with Go caught our attention."
    assert draft_message("Sara", sentence, "Northwind", "Backend engineer", "en") == (
        "Hi Sara,\nYour 6 years with Go caught our attention.\n"
        "We at Northwind are looking for a Backend engineer; "
        "if you are interested, we would love a short conversation."
    )
    assert draft_message(None, sentence, "", "Backend engineer", "en").startswith("Hi,\n")
    assert "We are looking for a Backend engineer" in draft_message(
        None, sentence, "", "Backend engineer", "en"
    )
    persian = draft_message(
        "سارا", "سابقه‌ی 6 ساله‌ی شما توجه ما را جلب کرد.", "نورث‌ویند", "مهندس بک‌اند", "fa"
    )
    lines = persian.split("\n")
    assert lines[0] == "سلام سارا،"
    assert "۶" in lines[1]
    assert "6" not in lines[1]
    assert lines[2].startswith("ما در نورث‌ویند برای نقش «مهندس بک‌اند»")


def test_only_outages_are_retried() -> None:
    for reason in ("ai_unavailable", "core_unavailable", "core_error_503", "core_error_429"):
        assert resumable(reason), reason
    for reason in ("core_error_403", "core_error_422", "core_error_5xx_extra", "brief_rejected"):
        assert not resumable(reason), reason
