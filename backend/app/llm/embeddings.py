"""Text embeddings for retrieval (docs/06_ai_modules.md §3).

- ``OpenAIEmbedder``: ``text-embedding-3-small`` shortened to 1024 dimensions (the
  ``dimensions`` parameter), multilingual, cheap. Used when an OpenAI key is set.
- ``HashEmbedder``: offline feature hashing of words and character trigrams. No
  model, no cost: lexical rather than semantic similarity, but good enough for
  tests and demos, and the keyword half of the hybrid search still works.

Vectors are L2-normalised, so cosine distance in pgvector compares them.
"""

from __future__ import annotations

import hashlib
import math
import re
from collections.abc import Sequence
from typing import Protocol

from openai import AsyncOpenAI, OpenAIError

from app.core.config import Settings

from .base import LLMError

DIMS = 1024
BATCH = 64
WORD = re.compile(r"\w+", re.UNICODE)


class Embedder(Protocol):
    model: str

    async def embed(self, texts: Sequence[str]) -> list[list[float]]: ...


def _normalise(vector: list[float]) -> list[float]:
    norm = math.sqrt(sum(v * v for v in vector))
    return [v / norm for v in vector] if norm else vector


class HashEmbedder:
    model = "hash-1024"

    def __init__(self, dims: int = DIMS) -> None:
        self.dims = dims

    def vector(self, text: str) -> list[float]:
        vector = [0.0] * self.dims
        for word in WORD.findall(text.lower()):
            features = [f"w:{word}"]
            padded = f"#{word}#"
            features += [f"c:{padded[i : i + 3]}" for i in range(len(padded) - 2)]
            for feature in features:
                digest = hashlib.blake2b(feature.encode(), digest_size=8).digest()
                index = int.from_bytes(digest[:4], "little") % self.dims
                sign = 1.0 if digest[4] & 1 else -1.0
                weight = 1.0 if feature.startswith("w:") else 0.5
                vector[index] += sign * weight
        return _normalise(vector)

    async def embed(self, texts: Sequence[str]) -> list[list[float]]:
        return [self.vector(text) for text in texts]


class OpenAIEmbedder:
    def __init__(
        self, *, api_key: str, model: str, client: AsyncOpenAI | None = None, dims: int = DIMS
    ) -> None:
        self.model = model
        self.dims = dims
        self._client = client or AsyncOpenAI(api_key=api_key, timeout=60, max_retries=2)

    async def embed(self, texts: Sequence[str]) -> list[list[float]]:
        vectors: list[list[float]] = []
        for start in range(0, len(texts), BATCH):
            batch = list(texts[start : start + BATCH])
            try:
                response = await self._client.embeddings.create(
                    model=self.model, input=batch, dimensions=self.dims
                )
            except OpenAIError as exc:
                raise LLMError(f"{type(exc).__name__}: {exc}") from exc
            ordered = sorted(response.data, key=lambda item: item.index)
            vectors += [_normalise(list(item.embedding)) for item in ordered]
        return vectors


def build_embedder(settings: Settings) -> Embedder:
    if settings.embedding_backend == "openai":
        return OpenAIEmbedder(
            api_key=settings.openai_api_key, model=settings.openai_embedding_model
        )
    return HashEmbedder()
