import asyncio
import json
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

import structlog

from ahanroba_api.context import Ctx
from ahanroba_api.domain import assist as rules
from ahanroba_api.services.core import audit
from ahanroba_common.errors import Problem
from ahanroba_common.platform import CoreError, CoreUnavailable
from ahanroba_common.ratelimit import Limit, enforce

log = structlog.get_logger(__name__)

ASSIST_LIMIT = Limit("ai-assist", 60, 60)
CLASSIFY_LIMIT = Limit("ai-classify", 60, 60)
CACHE_S = 900
ATTEMPTS = 2
PROMPTS = {
    rules.ASSIST: "prompts/ahanroba/page_assistant",
    rules.CLASSIFY: "prompts/ahanroba/item_sorter",
}
# Only emit these coarse categories. Never relay upstream messages or request bodies.
CORE_FAILURES = {402: "billing", 403: "refused", 429: "budget", 502: "invalid"}
STOP_REASONS = {
    "billing": "provider_rejected",
    "refused": "provider_rejected",
    "budget": "rate_limited",
    "invalid": "other",
    "number_check": "other",
}


@dataclass(slots=True)
class Outcome:
    body: dict[str, Any]
    source: str
    model: str | None = None
    reason: str | None = None
    calls: int = 0


def check(kind: str, request: dict[str, Any]) -> None:
    labels = [str(label["value"]) for label in request.get("labels") or []]
    if len(set(labels)) != len(labels):
        raise Problem(422, "validation-error", detail="Every label value is given once")
    if kind == rules.CLASSIFY:
        ids = [str(item["id"]) for item in request.get("items") or []]
        if len(set(ids)) != len(ids):
            raise Problem(422, "validation-error", detail="Every item id is given once")
        return
    if rules.context_bytes(request.get("context")) > rules.CONTEXT_BYTES:
        raise Problem(
            413,
            "payload-too-large",
            detail=f"context is larger than {rules.CONTEXT_BYTES} bytes",
            limit=rules.CONTEXT_BYTES,
        )
    if request.get("task") == "classify" and not labels:
        raise Problem(422, "validation-error", detail="labels are required when task is classify")


def _fallback(kind: str, request: dict[str, Any], reason: str, calls: int) -> Outcome:
    body = rules.rules_classify(request) if kind == rules.CLASSIFY else rules.rules_assist(request)
    log.info(
        "ai_assist_fallback",
        kind=kind,
        surface=request.get("surface"),
        task=request.get("task") or rules.CLASSIFY,
        reason=reason,
        model_calls=calls,
    )
    return Outcome(body=body, source="rules", reason=reason, calls=calls)


async def answer(ctx: Ctx, kind: str, request: dict[str, Any]) -> Outcome:
    masker = rules.Masker()
    deadline = time.monotonic() + ctx.services.settings.assist_deadline_s
    repair = ""
    calls = 0
    problems: list[str] = []
    for _ in range(ATTEMPTS):
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return _fallback(kind, request, "timeout", calls)
        variables = (
            rules.classify_variables(request, masker, repair)
            if kind == rules.CLASSIFY
            else rules.assist_variables(request, masker, repair)
        )
        try:
            raw, meta = await asyncio.wait_for(
                ctx.services.platform.chat(
                    PROMPTS[kind],
                    variables,
                    org_id=ctx.org_id,
                    locale=str(request.get("locale") or "en"),
                ),
                timeout=remaining,
            )
        except TimeoutError:
            return _fallback(kind, request, "timeout", calls)
        except CoreUnavailable:
            return _fallback(kind, request, "unavailable", calls)
        except CoreError as exc:
            reason = CORE_FAILURES.get(exc.status, "unavailable")
            return _fallback(kind, request, reason, calls)
        calls += 1
        raw = masker.unmask(raw if isinstance(raw, dict) else {})
        usable = False
        if kind == rules.CLASSIFY:
            body, problems, usable = rules.shape_classify(request, raw)
        else:
            body, problems = rules.shape_assist(request, raw)
        if not problems or (usable and calls == ATTEMPTS):
            model = str(meta.get("model") or "") or None
            return Outcome(body=body, source="model", model=model, calls=calls)
        repair = "; ".join(problems)
    reason = "number_check" if rules.is_number_problem(problems) else "invalid"
    return _fallback(kind, request, reason, calls)


async def respond(ctx: Ctx, kind: str, request: dict[str, Any]) -> dict[str, Any]:
    request = {**request, "product": rules.PRODUCT}
    check(kind, request)
    subject = f"{ctx.org_id}:{ctx.user_id}"
    limit = CLASSIFY_LIMIT if kind == rules.CLASSIFY else ASSIST_LIMIT
    await enforce(ctx.services.redis, limit, subject)
    key = f"ai:{kind}:{subject}:{rules.fingerprint(kind, request)}"
    if not request.get("refresh"):
        cached = await ctx.services.redis.get(key)
        if cached is not None:
            return {**json.loads(cached), "cached": True}
    outcome = await answer(ctx, kind, request)
    body: dict[str, Any] = {**outcome.body, "source": outcome.source, "model": outcome.model}
    if outcome.reason:
        body["stop_reason"] = STOP_REASONS.get(outcome.reason, "unavailable")
    if kind == rules.ASSIST:
        body["generated_at"] = datetime.now(UTC).isoformat()
    audit(
        ctx.session,
        ctx.org_id,
        ctx.user_id,
        f"ai.{kind}",
        None,
        product=rules.PRODUCT,
        surface=str(request.get("surface")),
        task=str(request.get("task") or rules.CLASSIFY),
        source=outcome.source,
    )
    if outcome.source == "model":
        await ctx.services.redis.set(key, json.dumps(body, ensure_ascii=False), ex=CACHE_S)
    return {**body, "cached": False}
