import asyncio
import os
import secrets

import httpx
import pytest
from redis.asyncio import Redis
from stack import Stack

from ahanroba_common.auth import JwtVerifier, ServiceTokenProvider, principal_from_claims
from ahanroba_common.errors import Problem
from ahanroba_common.platform import CoreError, CoreUnavailable, PlatformClient
from ahanroba_common.ratelimit import Limit, enforce, hit


def test_rate_limits_on_real_valkey(stack: Stack) -> None:
    async def run() -> None:
        redis = Redis.from_url(f"redis://127.0.0.1:{stack.infra.valkey.port(6379)}/5")
        rule = Limit("e2e", 2, 60)
        who = f"usr_{secrets.token_hex(4)}"
        try:
            first = await hit(redis, rule, who)
            assert first.remaining == 1
            assert first.headers()["RateLimit-Limit"] == "2"
            await enforce(redis, rule, who)
            with pytest.raises(Problem) as exc:
                await enforce(redis, rule, who)
            assert exc.value.status == 429
            assert exc.value.headers is not None
            assert "Retry-After" in exc.value.headers
        finally:
            await redis.aclose()

    asyncio.run(run())


def test_service_tokens_jwks_and_platform_errors_against_core(stack: Stack) -> None:
    secret = stack.secrets.clients["ahanroba-search"]

    async def run() -> None:
        tokens = ServiceTokenProvider(f"{stack.core}/oauth/token", "ahanroba-search", secret)
        first = await tokens.token()
        assert await tokens.token() == first
        verifier = JwtVerifier(f"{stack.core}/oauth/jwks", stack.core, "ahanroba-internal")
        principal = principal_from_claims(await verifier.verify(first), first, None)
        assert principal.is_service
        assert principal.client_id == "ahanroba-search"
        wrong = ServiceTokenProvider(f"{stack.core}/oauth/token", "ahanroba-search", "wrong-secret")
        with pytest.raises(httpx.HTTPStatusError):
            await wrong.token()
        client = PlatformClient(f"{stack.core}/platform/v1", tokens)
        try:
            with pytest.raises(CoreError) as missing:
                await client.chat_json("prompts/ahanroba/does_not_exist", {})
            assert missing.value.status == 404
            with pytest.raises(CoreError) as forbidden:
                await client.org("org_does_not_exist")
            assert forbidden.value.status == 404
            vectors = await client.embeddings(["برنامه‌نویس Go", "Go developer"])
            assert len(vectors) == 2
            assert len(vectors[0]) == len(vectors[1]) > 100
        finally:
            await client.aclose()
        offline = PlatformClient("http://127.0.0.1:9/platform/v1", tokens, timeout=1)
        try:
            with pytest.raises(CoreUnavailable):
                await offline.org_members("org_x")
        finally:
            await offline.aclose()

    asyncio.run(run())


@pytest.mark.ai
def test_ai_is_free_models_only(stack: Stack) -> None:
    env = stack.env["core"]
    assert env["CORE_AI_PROVIDER"] == "openai"
    assert env["CORE_AI_FREE_MODELS_ONLY"] == "true"
    assert env["CORE_AI_MODEL_FAST"].endswith(":free")
    assert env["CORE_AI_MODEL_SMART"].endswith(":free")
    assert os.environ.get("OPENROUTER_API_KEY")
