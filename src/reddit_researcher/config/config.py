from __future__ import annotations

import os
import time
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml
from dotenv import load_dotenv


@dataclass(frozen=True)
class RedditConfig:
    client_id: str
    client_secret: str
    user_agent: str


@dataclass(frozen=True)
class ProbeConfig:
    subreddit: str = "all"
    listing: str = "hot"
    time_filter: str = "day"
    post_limit: int = 100
    comment_sample: int = 10
    comment_replace_more_limit: int = 5
    qpm_cap: int = 90
    max_runtime_sec: int = 600
    raw_json: int = 1


@dataclass(frozen=True)
class SupabaseConfig:
    enabled: bool = False
    url: str = ""
    key: str = ""
    schema: str = "public"


@dataclass(frozen=True)
class EmbeddingsConfig:
    enabled: bool = False
    provider: str = "local"  # "local" | "openai"
    table: str = "post_embeddings_staging"
    model_name: str = "stub-embedding-model"
    dimensions: int | None = None
    max_comments: int = 50
    max_depth: int = 3
    max_chars: int = 8000
    batch_size: int = 16
    device: str = "auto"  # local-only
    timeout_s: int = 30
    max_retries: int = 3
    pilot_run: bool = False
    search_rpc: str = "search_post_embeddings_staging"


@dataclass(frozen=True)
class AppConfig:
    reddit: RedditConfig
    probe: ProbeConfig
    supabase: SupabaseConfig = SupabaseConfig()
    embeddings: EmbeddingsConfig = EmbeddingsConfig()


def _expand_env(value: Any) -> Any:
    if isinstance(value, str):
        return os.path.expandvars(value)
    if isinstance(value, Mapping):
        return {k: _expand_env(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_expand_env(v) for v in value]
    return value


def load_config(config_path: str | Path = "config.yaml") -> AppConfig:
    # Load .env if present
    load_dotenv(override=False)

    path = Path(config_path)
    if not path.exists():
        raise FileNotFoundError(f"Config file not found: {path}")

    with path.open("r", encoding="utf-8") as f:
        raw = yaml.safe_load(f) or {}

    raw = _expand_env(raw)

    reddit_raw = raw.get("reddit", {})
    probe_raw = raw.get("probe", {})
    supabase_raw = raw.get("supabase", {})
    embeddings_raw = raw.get("embeddings", {})

    reddit_cfg = RedditConfig(
        client_id=str(
            reddit_raw.get("client_id") or os.getenv("REDDIT_CLIENT_ID", "")
        ).strip(),
        client_secret=str(
            reddit_raw.get("client_secret") or os.getenv("REDDIT_CLIENT_SECRET", "")
        ).strip(),
        user_agent=str(
            reddit_raw.get(
                "user_agent",
                "theHaruspex:reddit-probe:v0.1 (by u/yourusername)",
            )
        ).strip(),
    )

    probe_cfg = ProbeConfig(
        subreddit=str(probe_raw.get("subreddit", ProbeConfig.subreddit)),
        listing=str(probe_raw.get("listing", ProbeConfig.listing)),
        time_filter=str(probe_raw.get("time_filter", ProbeConfig.time_filter)),
        post_limit=int(probe_raw.get("post_limit", ProbeConfig.post_limit)),
        comment_sample=int(
            probe_raw.get("comment_sample", ProbeConfig.comment_sample)
        ),
        comment_replace_more_limit=int(
            probe_raw.get(
                "comment_replace_more_limit",
                ProbeConfig.comment_replace_more_limit,
            )
        ),
        qpm_cap=int(probe_raw.get("qpm_cap", ProbeConfig.qpm_cap)),
        max_runtime_sec=int(
            probe_raw.get("max_runtime_sec", ProbeConfig.max_runtime_sec)
        ),
        raw_json=int(probe_raw.get("raw_json", ProbeConfig.raw_json)),
    )

    supabase_cfg = SupabaseConfig(
        enabled=bool(supabase_raw.get("enabled", False)),
        url=str(supabase_raw.get("url") or os.getenv("SUPABASE_URL", "")).strip(),
        key=str(supabase_raw.get("key") or os.getenv("SUPABASE_KEY", "")).strip(),
        schema=str(supabase_raw.get("schema", "public")),
    )

    dimensions_val = embeddings_raw.get("dimensions", EmbeddingsConfig.dimensions)
    dimensions = (
        int(dimensions_val)
        if dimensions_val not in (None, "")
        else EmbeddingsConfig.dimensions
    )
    embeddings_cfg = EmbeddingsConfig(
        enabled=bool(embeddings_raw.get("enabled", EmbeddingsConfig.enabled)),
        provider=str(embeddings_raw.get("provider", EmbeddingsConfig.provider)).strip()
        or EmbeddingsConfig.provider,
        table=str(embeddings_raw.get("table", EmbeddingsConfig.table)).strip(),
        model_name=str(
            embeddings_raw.get("model_name", EmbeddingsConfig.model_name)
        ).strip(),
        dimensions=dimensions,
        max_comments=int(
            embeddings_raw.get("max_comments", EmbeddingsConfig.max_comments)
        ),
        max_depth=int(embeddings_raw.get("max_depth", EmbeddingsConfig.max_depth)),
        max_chars=int(embeddings_raw.get("max_chars", EmbeddingsConfig.max_chars)),
        batch_size=int(embeddings_raw.get("batch_size", EmbeddingsConfig.batch_size)),
        device=str(embeddings_raw.get("device", EmbeddingsConfig.device)).strip(),
        timeout_s=int(embeddings_raw.get("timeout_s", EmbeddingsConfig.timeout_s)),
        max_retries=int(
            embeddings_raw.get("max_retries", EmbeddingsConfig.max_retries)
        ),
        pilot_run=bool(embeddings_raw.get("pilot_run", EmbeddingsConfig.pilot_run)),
        search_rpc=str(
            embeddings_raw.get("search_rpc", EmbeddingsConfig.search_rpc)
        ).strip(),
    )

    return AppConfig(
        reddit=reddit_cfg,
        probe=probe_cfg,
        supabase=supabase_cfg,
        embeddings=embeddings_cfg,
    )


def generate_run_id() -> str:
    return time.strftime("%Y%m%d_%H%M%S", time.gmtime())


