from __future__ import annotations

import logging
import time
from collections.abc import Sequence
from typing import Any, List

try:
    from openai import APIConnectionError, APITimeoutError, OpenAI, RateLimitError
except ImportError as exc:  # pragma: no cover - ensures helpful error if dependency is missing
    raise ImportError("The `openai` package is required for OpenAIEmbeddingClient") from exc

log = logging.getLogger(__name__)


class OpenAIEmbeddingClient:
    """Embedding client backed by OpenAI's hosted models."""

    def __init__(
        self,
        model: str,
        *,
        batch_size: int = 256,
        dimensions: int | None = None,
        timeout_s: int = 30,
        max_retries: int = 5,
        client: OpenAI | None = None,
    ) -> None:
        self._model = model
        self._batch_size = max(1, batch_size)
        self._dimensions = dimensions
        self._max_retries = max(1, max_retries)
        self._client = client or OpenAI(timeout=timeout_s, max_retries=max_retries)
        self._initial_backoff = 1.0
        self._max_backoff = 10.0

    @property
    def model_name(self) -> str:
        return self._model

    @property
    def dimensions(self) -> int | None:
        return self._dimensions

    def embed_texts(self, texts: Sequence[str]) -> list[list[float]]:
        if not texts:
            return []
        vectors: list[list[float]] = []
        for start in range(0, len(texts), self._batch_size):
            batch = list(texts[start : start + self._batch_size])
            if not batch:
                continue
            vectors.extend(self._embed_batch(batch))
        return vectors

    def _embed_batch(self, batch: Sequence[str]) -> list[list[float]]:
        params: dict[str, Any] = {
            "model": self._model,
            "input": list(batch),
        }
        if self._dimensions is not None:
            params["dimensions"] = self._dimensions

        last_error: Exception | None = None
        for attempt in range(self._max_retries):
            try:
                response = self._client.embeddings.create(**params)
                embeddings: List[list[float]] = []
                for item in response.data:
                    embedding = getattr(item, "embedding", None)
                    if embedding is None:
                        raise RuntimeError("OpenAI response missing embedding payload")
                    embeddings.append([float(value) for value in embedding])
                if len(embeddings) != len(batch):
                    raise RuntimeError(
                        f"OpenAI returned {len(embeddings)} embeddings for {len(batch)} inputs"
                    )
                return embeddings
            except (RateLimitError, APITimeoutError, APIConnectionError) as exc:
                last_error = exc
                delay = min(self._max_backoff, self._initial_backoff * (2**attempt))
                log.warning(
                    "OpenAI embeddings request failed (attempt %s/%s): %s; retrying in %.1fs",
                    attempt + 1,
                    self._max_retries,
                    exc,
                    delay,
                )
                time.sleep(delay)
            except Exception as exc:  # pragma: no cover - let unexpected errors surface
                raise
        if last_error is not None:
            raise last_error
        raise RuntimeError("OpenAI embedding batch failed without exception")
