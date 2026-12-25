import socket
import time

import pytest

from resana_core.ai.providers import OpenAICompatibleProvider, ProviderUnavailable

pytestmark = pytest.mark.anyio


async def _complete(provider: OpenAICompatibleProvider) -> None:
    await provider.complete(
        model="vendor/model:free",
        system="Reply with JSON.",
        messages=[{"role": "user", "content": "ok"}],
        schema={"type": "object"},
        max_tokens=8,
        temperature=0.0,
    )


async def test_an_unreachable_provider_fails_fast_for_a_while() -> None:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    provider = OpenAICompatibleProvider(
        f"http://127.0.0.1:{port}", "key", 5.0, max_retries=1, outage_s=60.0
    )
    try:
        with pytest.raises(ProviderUnavailable):
            await _complete(provider)
        started = time.monotonic()
        with pytest.raises(ProviderUnavailable, match="unreachable"):
            await _complete(provider)
        assert time.monotonic() - started < 0.5
    finally:
        await provider.aclose()
