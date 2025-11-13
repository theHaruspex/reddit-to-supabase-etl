from __future__ import annotations

from typing import Optional

from reddit_researcher.config.config import EmbeddingsConfig

from .client import (
    EmbeddingClient,
    HashingEmbeddingClient,
    SentenceTransformerEmbeddingClient,
    build_embedding_row,
)
from .openai_client import OpenAIEmbeddingClient
from .text import build_post_thread_text

__all__ = [
    "EmbeddingClient",
    "HashingEmbeddingClient",
    "SentenceTransformerEmbeddingClient",
    "OpenAIEmbeddingClient",
    "create_embedding_client",
    "build_embedding_row",
    "build_post_thread_text",
]


def create_embedding_client(
    cfg: EmbeddingsConfig, *, allow_disabled: bool = False
) -> Optional[EmbeddingClient]:
    """
    Instantiate the configured embedding provider.
    Returns None when embeddings are disabled (unless allow_disabled=True).
    """

    if not cfg.enabled and not allow_disabled:
        return None

    provider = (cfg.provider or "local").strip().lower()
    batch_size = max(1, cfg.batch_size)

    if provider == "openai":
        return OpenAIEmbeddingClient(
            model=cfg.model_name,
            batch_size=batch_size,
            dimensions=cfg.dimensions,
            timeout_s=cfg.timeout_s,
            max_retries=cfg.max_retries,
        )

    if provider == "local":
        return SentenceTransformerEmbeddingClient(
            model_name=cfg.model_name,
            device=cfg.device,
            batch_size=batch_size,
            max_retries=cfg.max_retries,
        )

    if provider == "hash":
        dim = cfg.dimensions or 64
        return HashingEmbeddingClient(dim=dim)

    raise ValueError(f"Unsupported embeddings provider: {cfg.provider!r}")

