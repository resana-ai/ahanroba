from typing import Any

import pytest

from resana_core.ai.gateway import ConfigurationError, build_provider
from resana_core.settings import Settings


def _settings(**overrides: Any) -> Settings:
    return Settings(
        database_url="postgresql+asyncpg://core:core@localhost/core",
        secret_key="s" * 32,
        contact_hash_key="h" * 32,
        kafka_bootstrap="localhost:9092",
        **overrides,
    )


def test_no_provider_needs_no_model() -> None:
    assert build_provider(_settings(ai_provider="none")) is None


def test_a_provider_without_named_models_stops_at_startup() -> None:
    settings = _settings(
        ai_provider="openai", openai_base_url="http://ai.localhost:4000/v1", ai_model_fast="fast"
    )
    with pytest.raises(ConfigurationError, match="CORE_AI_MODEL_SMART"):
        build_provider(settings)


def test_a_provider_with_named_models_is_built() -> None:
    settings = _settings(
        ai_provider="openai",
        openai_base_url="http://ai.localhost:4000/v1",
        ai_model_fast="resana-fast",
        ai_model_smart="resana-chat",
    )
    assert build_provider(settings) is not None
