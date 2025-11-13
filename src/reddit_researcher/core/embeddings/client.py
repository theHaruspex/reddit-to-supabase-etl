from __future__ import annotations

import logging
from collections.abc import Sequence
from typing import Any, Optional, Protocol

from sentence_transformers import SentenceTransformer

from .text import build_post_thread_text

log = logging.getLogger(__name__)


class EmbeddingClient(Protocol):
    def embed_texts(self, texts: Sequence[str]) -> list[list[float]]:
        ...


class HashingEmbeddingClient:
    """
    Deterministic stub embedding client that hashes text into pseudo-vectors.
    Useful for tests without external dependencies.
    """

    def __init__(self, dim: int = 64) -> None:
        self._dim = dim

    def embed_texts(self, texts: Sequence[str]) -> list[list[float]]:
        import hashlib

        embeddings: list[list[float]] = []
        for text in texts:
            digest = hashlib.sha256(text.encode("utf-8")).digest()
            repeats = (self._dim + len(digest) - 1) // len(digest)
            stream = (digest * repeats)[: self._dim]
            embeddings.append([byte / 255.0 for byte in stream])
        return embeddings


class SentenceTransformerEmbeddingClient:
    """
    Real embedding client backed by Sentence-Transformers.
    """

    def __init__(
        self,
        model_name: str,
        *,
        device: str = "auto",
        batch_size: int = 16,
        max_retries: int = 3,
    ) -> None:
        self._model_name = model_name
        self._batch_size = max(1, batch_size)
        self._max_retries = max(1, max_retries)
        device_arg = None if device == "auto" else device
        self._model = SentenceTransformer(model_name, device=device_arg)
        self._device = self._model.device if device_arg is None else device_arg

    @property
    def model_name(self) -> str:
        return self._model_name

    @property
    def device(self) -> str:
        return str(self._device)

    def embed_texts(self, texts: Sequence[str]) -> list[list[float]]:
        results: list[list[float]] = []
        for start in range(0, len(texts), self._batch_size):
            batch = list(texts[start : start + self._batch_size])
            results.extend(self._encode_with_retries(batch))
        return results

    def _encode_with_retries(self, texts: Sequence[str]) -> list[list[float]]:
        attempt = 0
        batch_size = len(texts)
        while True:
            try:
                vectors = self._model.encode(
                    list(texts),
                    batch_size=batch_size,
                    convert_to_numpy=True,
                    convert_to_tensor=False,
                    show_progress_bar=False,
                )
                return [list(map(float, vec)) for vec in vectors]
            except RuntimeError as exc:
                if "out of memory" in str(exc).lower() and batch_size > 1:
                    batch_size = max(1, batch_size // 2)
                    log.warning(
                        "OOM during embedding encode; retrying with smaller batch_size=%s",
                        batch_size,
                    )
                else:
                    attempt += 1
                    if attempt >= self._max_retries:
                        raise
                    log.warning("Retrying embedding encode after error: %s", exc)


def build_embedding_row(
    post: MappingStrAny,
    comments: Sequence[MappingStrAny],
    *,
    run_id: str | None,
    model_name: str,
    embedding_client: Optional[EmbeddingClient],
    max_depth: int,
    max_comments: int,
    max_chars: int,
    vector: Optional[Sequence[float]] = None,
    thread_text: str | None = None,
) -> dict[str, Any]:
    if thread_text is None:
        thread_text = build_post_thread_text(
            post,
            comments,
            max_depth=max_depth,
            max_comments=max_comments,
            max_chars=max_chars,
        )
    if vector is None:
        if embedding_client is None:
            raise ValueError("embedding_client is required when vector is not provided")
        vector = embedding_client.embed_texts([thread_text])[0]
    vector_list = [float(value) for value in vector]
    return {
        "post_id": post.get("id"),
        "run_id": run_id,
        "model": model_name,
        "kind": "post_with_thread",
        "subreddit": post.get("subreddit"),
        "created_utc": post.get("created_utc"),
        "score": post.get("score"),
        "num_comments": post.get("num_comments"),
        "text_for_embedding": thread_text,
        "embedding": vector_list,
    }


MappingStrAny = dict[str, Any]

