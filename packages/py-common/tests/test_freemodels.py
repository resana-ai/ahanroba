"""Model choice against today's live OpenRouter catalog (public, no key, no quota)."""

from collections.abc import Mapping
from typing import Any

import pytest

from ahanroba_common.freemodels import (
    ModelPolicy,
    choose,
    fetch_catalog,
    params_b,
    usable,
)


@pytest.fixture(scope="module")
def catalog() -> list[Mapping[str, Any]]:
    live = fetch_catalog()
    assert live, "the OpenRouter catalog could not be read"
    return live


def test_sizes_are_read_from_model_names() -> None:
    assert params_b({"name": "LiquidAI: LFM3-1.7B (free)"}) == 1.7
    assert (
        params_b({"hugging_face_id": "nvidia/NVIDIA-Nemotron-3.5-Super-VL-120B-A12B-BF16"}) == 120
    )
    assert params_b({"id": "google/gemma-4-26b-a4b-it:free"}) == 26
    assert params_b({"id": "vendor/model-v1.1:free", "name": "Model 1.1"}) is None


def test_today_s_choice_is_free_json_capable_and_listed(catalog: list[Mapping[str, Any]]) -> None:
    choice = choose(catalog)
    assert choice is not None, "no usable free model is listed today"
    listed = {str(m["id"]): m for m in catalog}
    chosen = [choice.smart, choice.fast, *choice.fallbacks]
    assert len(set(chosen)) == len(chosen)
    assert len(choice.fallbacks) <= ModelPolicy().max_fallbacks
    for model_id in chosen:
        model = listed[model_id]
        assert usable(model), model_id
        assert model_id.endswith(":free")
        assert not model_id.startswith("~")
        assert set(model["supported_parameters"]) & {"response_format", "structured_outputs"}
        size = params_b(model)
        assert size is None or size >= ModelPolicy().min_params_b


def test_aliases_paid_models_and_routers_are_never_chosen(
    catalog: list[Mapping[str, Any]],
) -> None:
    for model in catalog:
        model_id = str(model["id"])
        if model_id.startswith(("~", "openrouter/")) or not model_id.endswith(":free"):
            assert not usable(model), model_id


def test_the_policy_narrows_the_choice(catalog: list[Mapping[str, Any]]) -> None:
    assert choose(catalog, ModelPolicy(min_context=10**9)) is None
    big = ModelPolicy(min_params_b=10**6)
    for model in catalog:
        if usable(model, big):
            assert params_b(model) is None
    assert choose([]) is None
