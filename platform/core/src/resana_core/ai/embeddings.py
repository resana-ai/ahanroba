import asyncio
import threading
import time
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import numpy as np


class EmbeddingsUnavailable(Exception):
    pass


class LocalEmbedder:
    def __init__(
        self, model_name: str, cache_dir: Path, retry_after_s: float = 60.0, wait_s: float = 120.0
    ) -> None:
        self.model_name = model_name
        self._cache_dir = cache_dir
        self._model: Any = None
        self._lock = threading.Lock()
        self._dim: int | None = None
        self._retry_after_s = retry_after_s
        self._wait_s = wait_s
        self._failed_at: float | None = None

    def _load(self) -> Any:
        if self._model is not None:
            return self._model
        if self._failed_at is not None and time.monotonic() - self._failed_at < self._retry_after_s:
            raise EmbeddingsUnavailable("embedding model failed to load; retrying later")
        acquired = (
            self._lock.acquire(timeout=self._wait_s)
            if self._failed_at is None
            else self._lock.acquire(blocking=False)
        )
        if not acquired:
            raise EmbeddingsUnavailable("embedding model is loading")
        try:
            if self._model is None:
                from fastembed import TextEmbedding

                self._cache_dir.mkdir(parents=True, exist_ok=True)
                try:
                    self._model = TextEmbedding(self.model_name, cache_dir=str(self._cache_dir))
                except Exception as exc:
                    self._failed_at = time.monotonic()
                    raise EmbeddingsUnavailable(str(exc)) from exc
                self._failed_at = None
            return self._model
        finally:
            self._lock.release()

    def _embed_sync(self, texts: list[str]) -> list[list[float]]:
        model = self._load()
        vectors = np.array(list(model.embed(texts, batch_size=32)), dtype=np.float32)
        norms = np.linalg.norm(vectors, axis=1, keepdims=True)
        norms[norms == 0] = 1.0
        normalized = vectors / norms
        self._dim = int(normalized.shape[1])
        return [row.tolist() for row in normalized]

    async def embed(self, texts: Sequence[str]) -> list[list[float]]:
        if not texts:
            return []
        return await asyncio.to_thread(self._embed_sync, [t if t.strip() else "-" for t in texts])

    async def warm(self) -> None:
        await self.embed(["warm up"])

    @property
    def dim(self) -> int | None:
        return self._dim


def cosine(a: Sequence[float], b: Sequence[float]) -> float:
    va, vb = np.asarray(a, dtype=np.float32), np.asarray(b, dtype=np.float32)
    denom = float(np.linalg.norm(va) * np.linalg.norm(vb)) or 1.0
    return float(np.dot(va, vb) / denom)


def similarity_matrix(queries: Sequence[Sequence[float]], docs: Sequence[Sequence[float]]) -> Any:
    q = np.asarray(queries, dtype=np.float32)
    d = np.asarray(docs, dtype=np.float32)
    if q.size == 0 or d.size == 0:
        return np.zeros((len(queries), len(docs)), dtype=np.float32)
    return q @ d.T
