import json
import time
from typing import Any

import structlog
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from ahanroba_common.ids import new_id
from resana_core.ai.prompts import Prompt, PromptRegistry
from resana_core.ai.providers import (
    AnthropicProvider,
    ChatProvider,
    Completion,
    OpenAICompatibleProvider,
    ProviderRejected,
    ProviderUnavailable,
)
from resana_core.models import AiCall
from resana_core.settings import Settings

log = structlog.get_logger()


class AiUnavailable(Exception):
    pass


class AiInvalidOutput(Exception):
    def __init__(self, errors: list[str]) -> None:
        super().__init__("; ".join(errors[:5]))
        self.errors = errors


class UnknownPrompt(Exception):
    pass


class ConfigurationError(Exception):
    pass


def configured_models(settings: Settings) -> list[str]:
    models = [settings.ai_model_fast, settings.ai_model_smart, *settings.ai_fallback_models]
    return [m for m in models if m]


def check_free_models(settings: Settings) -> None:
    if not settings.ai_free_models_only:
        return
    paid = [m for m in configured_models(settings) if not m.endswith(":free")]
    if paid:
        raise ConfigurationError(f"only free models are allowed, got: {', '.join(paid)}")


def build_provider(settings: Settings) -> ChatProvider | None:
    check_free_models(settings)
    if settings.ai_provider != "none" and not (settings.ai_model_fast and settings.ai_model_smart):
        raise ConfigurationError(
            "CORE_AI_MODEL_FAST and CORE_AI_MODEL_SMART name the models to call "
            f"when CORE_AI_PROVIDER is {settings.ai_provider}"
        )
    if settings.ai_provider == "anthropic" and settings.anthropic_api_key:
        return AnthropicProvider(
            settings.anthropic_api_key.get_secret_value(), settings.ai_timeout_s
        )
    if settings.ai_provider == "openai" and settings.openai_base_url:
        key = settings.openai_api_key.get_secret_value() if settings.openai_api_key else None
        return OpenAICompatibleProvider(
            settings.openai_base_url,
            key,
            settings.ai_timeout_s,
            fallback_models=settings.ai_fallback_models,
            max_retries=settings.ai_max_retries,
            app_name=settings.ai_app_name,
            app_url=settings.ai_app_url,
            extra_body=settings.ai_extra_body,
        )
    return None


class Gateway:
    def __init__(
        self,
        settings: Settings,
        registry: PromptRegistry,
        provider: ChatProvider | None,
        sessionmaker: async_sessionmaker[AsyncSession],
    ) -> None:
        self.settings = settings
        self.registry = registry
        self.provider = provider
        self._sessionmaker = sessionmaker

    @property
    def available(self) -> bool:
        return self.provider is not None

    def model_for(self, prompt: Prompt) -> str:
        return (
            self.settings.ai_model_smart if prompt.tier == "smart" else self.settings.ai_model_fast
        )

    async def _record(
        self,
        prompt: Prompt,
        model: str,
        org_id: str | None,
        caller: str,
        status: str,
        started: float,
        input_tokens: int,
        output_tokens: int,
        cost: int,
    ) -> None:
        async with self._sessionmaker() as session, session.begin():
            session.add(
                AiCall(
                    id=new_id("aic"),
                    org_id=org_id,
                    caller=caller,
                    prompt_id=prompt.id,
                    prompt_version=prompt.version,
                    model=model,
                    input_tokens=input_tokens,
                    output_tokens=output_tokens,
                    cost_irr=cost,
                    latency_ms=int((time.monotonic() - started) * 1000),
                    status=status,
                )
            )

    async def complete(
        self,
        prompt_id: str,
        variables: dict[str, Any],
        *,
        locale: str,
        org_id: str | None,
        caller: str,
    ) -> tuple[dict[str, Any], dict[str, Any], Prompt]:
        prompt = self.registry.get(prompt_id)
        if prompt is None:
            raise UnknownPrompt(prompt_id)
        if self.provider is None:
            raise AiUnavailable("no AI provider is configured")
        system, user = prompt.render(variables, locale)
        model = self.model_for(prompt)
        if self.settings.ai_free_models_only and not model.endswith(":free"):
            raise ConfigurationError(f"model {model} is not a free model")
        messages = [{"role": "user", "content": user}]
        started = time.monotonic()
        tokens_in = tokens_out = 0
        errors: list[str] = ["no answer"]
        completion: Completion | None = None
        for _ in range(2):
            try:
                completion = await self.provider.complete(
                    model=model,
                    system=system,
                    messages=messages,
                    schema=prompt.schema,
                    max_tokens=prompt.max_tokens,
                    temperature=prompt.temperature,
                )
            except ProviderUnavailable as exc:
                log.warning(
                    "ai_provider_unavailable", prompt_id=prompt.id, model=model, reason=str(exc)
                )
                await self._record(
                    prompt, model, org_id, caller, "unavailable", started, tokens_in, tokens_out, 0
                )
                raise AiUnavailable(str(exc)) from exc
            except ProviderRejected as exc:
                log.warning(
                    "ai_provider_rejected", prompt_id=prompt.id, model=model, reason=str(exc)
                )
                await self._record(
                    prompt, model, org_id, caller, "rejected", started, tokens_in, tokens_out, 0
                )
                raise AiUnavailable(str(exc)) from exc
            tokens_in += completion.input_tokens
            tokens_out += completion.output_tokens
            errors = (
                ["the answer was not a JSON object"]
                if completion.content is None
                else prompt.validate(completion.content)
            )
            if not errors:
                break
            messages = [
                *messages,
                {"role": "assistant", "content": completion.raw or "{}"},
                {
                    "role": "user",
                    "content": "The previous answer did not match the required JSON schema:\n- "
                    + "\n- ".join(errors[:8])
                    + "\nReturn only a corrected JSON object.",
                },
            ]
        if completion is None:
            raise AiUnavailable("no completion")
        usage_cost = round(
            tokens_in * self.settings.ai_cost_per_mtok_in_irr / 1_000_000
            + tokens_out * self.settings.ai_cost_per_mtok_out_irr / 1_000_000
        )
        await self._record(
            prompt,
            completion.model,
            org_id,
            caller,
            "ok" if not errors else "invalid",
            started,
            tokens_in,
            tokens_out,
            usage_cost,
        )
        if errors or completion.content is None:
            log.warning("ai_invalid_output", prompt_id=prompt.id, errors=errors[:3])
            raise AiInvalidOutput(errors)
        usage = {
            "input_tokens": tokens_in,
            "output_tokens": tokens_out,
            "total_tokens": tokens_in + tokens_out,
            "cost": {"amount": usage_cost, "currency": "IRR"},
        }
        return completion.content, {"model": completion.model, "usage": usage}, prompt

    async def chat_response(
        self,
        prompt_id: str,
        variables: dict[str, Any],
        *,
        locale: str,
        org_id: str | None,
        caller: str,
    ) -> dict[str, Any]:
        content, meta, prompt = await self.complete(
            prompt_id, variables, locale=locale, org_id=org_id, caller=caller
        )
        return {
            "id": new_id("cmpl"),
            "model": meta["model"],
            "prompt_id": prompt.id,
            "prompt_version": prompt.version,
            "choices": [
                {
                    "index": 0,
                    "message": {
                        "role": "assistant",
                        "content": json.dumps(content, ensure_ascii=False),
                    },
                    "finish_reason": "stop",
                }
            ],
            "usage": meta["usage"],
        }

    async def aclose(self) -> None:
        if self.provider is not None:
            await self.provider.aclose()
