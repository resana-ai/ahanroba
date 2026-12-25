from pathlib import Path

import pytest

from resana_core.ai.embeddings import EmbeddingsUnavailable, LocalEmbedder

pytestmark = pytest.mark.anyio


async def test_a_failed_model_load_fails_fast_until_the_retry_window(tmp_path: Path) -> None:
    embedder = LocalEmbedder("no-such-org/no-such-model", tmp_path, retry_after_s=60)
    with pytest.raises(EmbeddingsUnavailable):
        await embedder.embed(["hello"])
    failed_at = embedder._failed_at
    assert failed_at is not None
    with pytest.raises(EmbeddingsUnavailable, match="retrying later"):
        await embedder.embed(["hello again"])
    assert embedder._failed_at == failed_at


async def test_after_the_retry_window_the_load_is_attempted_again(tmp_path: Path) -> None:
    embedder = LocalEmbedder("no-such-org/no-such-model", tmp_path, retry_after_s=0)
    with pytest.raises(EmbeddingsUnavailable):
        await embedder.embed(["hello"])
    first = embedder._failed_at
    with pytest.raises(EmbeddingsUnavailable) as again:
        await embedder.embed(["hello"])
    assert "retrying later" not in str(again.value)
    assert first is not None
    assert embedder._failed_at is not None
    assert embedder._failed_at >= first


async def test_empty_input_needs_no_model(tmp_path: Path) -> None:
    embedder = LocalEmbedder("no-such-org/no-such-model", tmp_path)
    assert await embedder.embed([]) == []
