from pathlib import Path
from typing import Any

import pytest

from ahanroba_api.domain import assist as rules
from resana_core.ai.prompts import PromptRegistry

ROOT = Path(__file__).resolve().parents[2]
REQUEST: dict[str, Any] = {
    "surface": "talent.pool",
    "task": "summarize",
    "locale": "en",
    "title": "Backend engineers",
    "context": {"people": 37, "owner": "sara@example.com"},
    "labels": [{"value": "warm", "description": "people answer"}, {"value": "cold"}],
    "instruction": "Where do we stand?",
}


@pytest.fixture(scope="module")
def registry() -> PromptRegistry:
    return PromptRegistry(ROOT / "prompts")


@pytest.mark.parametrize("task", rules.TASKS)
def test_the_page_assistant_prompt_renders_for_every_task(
    registry: PromptRegistry, task: str
) -> None:
    prompt = registry.get("prompts/ahanroba/page_assistant")
    assert prompt is not None
    masker = rules.Masker()
    variables = rules.assist_variables({**REQUEST, "task": task}, masker, "")
    system, user = prompt.render(variables, "fa" if task == "explain" else "en")
    system = " ".join(system.split())
    assert "the part of the product called talent pool" in system
    assert "never begin a point's text with the tone word" in system
    assert ("Write in Persian." if task == "explain" else "Write in English.") in system
    assert "Title: Backend engineers" in user
    assert "What the person asked: Where do we stand?" in user
    assert '"owner": "[EMAIL_1]"' in user
    assert "sara@example.com" not in user
    assert ("- warm: people answer" in user) is (task == "classify")
    assert "could not be used" not in user
    assert "{%" not in system + user
    marks = {
        "summarize": "Summarize what matters here",
        "classify": "Choose the one label that fits best",
        "suggest": "Suggest what to do next",
        "explain": "Explain in plain words",
        "draft": "Write the text the person asked for in draft",
    }
    assert [mark for mark in marks.values() if mark in system] == [marks[task]]


def test_a_repair_note_and_a_bare_request_render_too(registry: PromptRegistry) -> None:
    prompt = registry.get("prompts/ahanroba/page_assistant")
    assert prompt is not None
    bare = {"surface": "page", "task": "explain", "context": {}}
    _, user = prompt.render(rules.assist_variables(bare, rules.Masker(), ""), "en")
    assert user.strip() == "What the page shows:\n{}"
    _, again = prompt.render(
        rules.assist_variables(bare, rules.Masker(), "the headline is empty"), "en"
    )
    assert again.strip().endswith(
        "Your previous answer could not be used: the headline is empty. "
        "Answer again and fix exactly that."
    )


def test_the_prompt_schemas_accept_what_the_checks_expect(registry: PromptRegistry) -> None:
    page = registry.get("prompts/ahanroba/page_assistant")
    sorter = registry.get("prompts/ahanroba/item_sorter")
    assert page is not None
    assert sorter is not None
    good = {
        "headline": "37 people.",
        "points": [{"text": "37 people are in the pool.", "tone": "good"}],
        "label": "",
        "confidence": 0,
        "rationale": "",
        "actions": [{"label": "Review", "prompt": "Review the 37 people"}],
        "draft": "",
    }
    assert page.validate(good) == []
    assert page.validate({**good, "points": [{"text": "x", "tone": "loud"}]}) != []
    assert page.validate({"headline": "only this"}) != []
    answer = {"items": [{"n": 1, "label": "warm", "confidence": 0.9, "rationale": "Says yes."}]}
    assert sorter.validate(answer) == []
    assert sorter.validate({"items": [{"n": "1", "label": "warm"}]}) != []


def test_the_item_sorter_prompt_numbers_the_items(registry: PromptRegistry) -> None:
    prompt = registry.get("prompts/ahanroba/item_sorter")
    assert prompt is not None
    request = {
        "surface": "inbox",
        "labels": REQUEST["labels"],
        "items": [{"id": "m1", "text": "Call 09121234567"}, {"id": "m2", "text": "No thanks"}],
        "instruction": "",
    }
    system, user = prompt.render(rules.classify_variables(request, rules.Masker(), ""), "fa")
    assert "Write the rationale in Persian." in system
    assert "Labels:\n- warm: people answer\n- cold: no description" in user
    assert "Items:\n1. Call [PHONE_1]\n2. No thanks" in user
    assert "What the person asked" not in user
    assert "m1" not in user
    _, again = prompt.render(
        rules.classify_variables({**request, "instruction": "Sort"}, rules.Masker(), "1 missing"),
        "en",
    )
    assert "What the person asked: Sort" in again
    assert again.strip().endswith(
        "could not be used: 1 missing. Answer again and fix exactly that."
    )
