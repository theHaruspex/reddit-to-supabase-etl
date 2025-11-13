#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import logging
from typing import Any

from reddit_researcher.apis.supabase.client import make_supabase
from reddit_researcher.config.config import AppConfig, load_config
from reddit_researcher.core.embeddings import create_embedding_client


log = logging.getLogger(__name__)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Ad-hoc semantic search against post_embeddings_staging (pgvector)."
    )
    parser.add_argument("query", help="Natural language query text")
    parser.add_argument(
        "--config",
        default="config.yaml",
        help="Path to config file (default: %(default)s)",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=5,
        help="Number of matches to return (default: %(default)s)",
    )
    parser.add_argument(
        "--threshold",
        type=float,
        default=1.0,
        help="Maximum cosine distance (default: %(default)s)",
    )
    parser.add_argument(
        "--subreddit",
        default=None,
        help="Optional subreddit filter",
    )
    parser.add_argument(
        "--log-level",
        default="INFO",
        help="Logging level (default: %(default)s)",
    )
    return parser.parse_args()


def ensure_supabase(cfg: AppConfig) -> None:
    if not (cfg.supabase.enabled and cfg.supabase.url and cfg.supabase.key):
        raise RuntimeError("Supabase must be enabled to run semantic searches.")


def perform_search(cfg: AppConfig, args: argparse.Namespace) -> list[dict[str, Any]]:
    ensure_supabase(cfg)
    handle = make_supabase(cfg.supabase.url, cfg.supabase.key, cfg.supabase.schema)

    client = create_embedding_client(cfg.embeddings, allow_disabled=True)
    if client is None:
        raise RuntimeError("Embeddings provider must be configured to run the semantic probe.")
    query_vector = client.embed_texts([args.query])[0]

    payload = {
        "p_query_embedding": query_vector,
        "p_match_limit": args.limit,
        "p_match_threshold": args.threshold,
        "p_subreddit": args.subreddit,
    }
    rpc_name = cfg.embeddings.search_rpc or "search_post_embeddings_staging"
    result = handle.client.rpc(rpc_name, payload).execute()
    data = getattr(result, "data", None)
    if data is None and isinstance(result, dict):
        data = result.get("data")
    return data or []


def main() -> None:
    args = parse_args()
    logging.basicConfig(level=getattr(logging, args.log_level.upper(), logging.INFO))
    cfg = load_config(args.config)
    matches = perform_search(cfg, args)
    print(json.dumps(matches, indent=2, default=str))


if __name__ == "__main__":
    main()

