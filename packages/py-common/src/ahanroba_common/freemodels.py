"""Pick free OpenRouter models that can answer with JSON, from the live catalog.

OpenRouter retires free models every few weeks, so no model id is written down here: the
development tools and the end-to-end stack read the public catalog (``GET /api/v1/models``, no
key needed) and rank what is listed today by what the catalog says about each model. When the
catalog cannot be read there is no choice, and AI stays off until it can.
"""

import json
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx

CATALOG_URL = "https://openrouter.ai/api/v1/models"
_SIZE = re.compile(r"(?<![\w.])(\d+(?:\.\d+)?)B(?![a-z])", re.IGNORECASE)


@dataclass(frozen=True, slots=True)
class ModelPolicy:
    """What a free model needs before Ahanroba's prompts are sent to it.

    ``min_context``: tokens of context (assessments carry a whole CV); ``min_params_b``: billions
    of parameters when the catalog names them (tiny models do not follow the prompts' schemas);
    ``expiry_margin``: skip models OpenRouter will retire this soon; ``max_fallbacks``: OpenRouter
    tries at most the model plus two fallbacks per request.
    """

    min_context: int = 32_000
    min_params_b: float = 7.0
    expiry_margin: timedelta = timedelta(days=7)
    max_fallbacks: int = 2


@dataclass(frozen=True, slots=True)
class ModelChoice:
    fast: str
    smart: str
    fallbacks: tuple[str, ...]

    def as_env(self) -> dict[str, str]:
        return {
            "CORE_AI_MODEL_FAST": self.fast,
            "CORE_AI_MODEL_SMART": self.smart,
            "CORE_AI_FALLBACK_MODELS": json.dumps(list(self.fallbacks)),
        }


def params_b(model: Mapping[str, Any]) -> float | None:
    """Total parameters in billions as the model's name or Hugging Face id states them."""
    sizes = [
        float(m)
        for field in ("hugging_face_id", "name", "id")
        for m in _SIZE.findall(str(model.get(field) or ""))
    ]
    return max(sizes) if sizes else None


def _expires_soon(model: Mapping[str, Any], policy: ModelPolicy, today: datetime) -> bool:
    raw = model.get("expiration_date")
    if not raw:
        return False
    try:
        expires = datetime.fromisoformat(str(raw))
    except ValueError:
        return True
    if expires.tzinfo is None:
        expires = expires.replace(tzinfo=UTC)
    return expires - today < policy.expiry_margin


def usable(
    model: Mapping[str, Any], policy: ModelPolicy = ModelPolicy(), today: datetime | None = None
) -> bool:
    """A free, non-alias model that answers in JSON, has room, is big enough and is not leaving."""
    model_id = str(model.get("id") or "")
    params = set(model.get("supported_parameters") or [])
    size = params_b(model)
    return (
        model_id.endswith(":free")
        and not model_id.startswith("~")
        and bool(params & {"response_format", "structured_outputs"})
        and int(model.get("context_length") or 0) >= policy.min_context
        and (size is None or size >= policy.min_params_b)
        and not _expires_soon(model, policy, today or datetime.now(UTC))
    )


def _rank(model: Mapping[str, Any]) -> tuple[bool, bool, float, int, int]:
    size = params_b(model)
    return (
        "structured_outputs" in (model.get("supported_parameters") or []),
        size is not None,
        size or 0.0,
        int(model.get("context_length") or 0),
        int(model.get("created") or 0),
    )


def choose(
    catalog: Iterable[Mapping[str, Any]],
    policy: ModelPolicy = ModelPolicy(),
    today: datetime | None = None,
) -> ModelChoice | None:
    """Rank today's usable free models and assign the tiers.

    Strict JSON-schema support first, then the stated size, context and recency. The best model
    takes the smart tier and the next one the fast tier, so one model's free rate limit does not
    stop both; the rest become OpenRouter fallbacks. ``None`` when nothing qualifies.
    """
    ranked = sorted((m for m in catalog if usable(m, policy, today)), key=_rank, reverse=True)
    ids = [str(m["id"]) for m in ranked]
    if not ids:
        return None
    smart = ids[0]
    fast = ids[1] if len(ids) > 1 else smart
    rest = tuple(i for i in ids if i not in {fast, smart})
    return ModelChoice(fast, smart, rest[: policy.max_fallbacks])


def fetch_catalog(timeout: float = 10.0) -> list[Mapping[str, Any]] | None:
    try:
        resp = httpx.get(CATALOG_URL, timeout=timeout)
        resp.raise_for_status()
        data = resp.json().get("data") or []
    except httpx.HTTPError, ValueError, AttributeError:
        return None
    return [m for m in data if isinstance(m, Mapping)]


def fetch_choice(policy: ModelPolicy = ModelPolicy(), timeout: float = 10.0) -> ModelChoice | None:
    """Today's choice, or ``None`` when the catalog cannot be read or lists nothing usable."""
    catalog = fetch_catalog(timeout)
    return choose(catalog, policy) if catalog is not None else None
