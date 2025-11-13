#!/usr/bin/env python3
from __future__ import annotations

import argparse
import logging
from collections import defaultdict
from dataclasses import replace
from typing import Any

from reddit_researcher.apis.supabase.client import make_supabase
from reddit_researcher.apis.supabase.sink import upsert_post_embeddings_table
from reddit_researcher.config.config import AppConfig, load_config
from reddit_researcher.core.embeddings import (
    create_embedding_client,
    build_embedding_row,
    build_post_thread_text,
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Backfill post embeddings for historical Reddit data."
    )
    parser.add_argument(
        "--config",
        default="config.yaml",
        help="Path to config file (default: %(default)s)",
    )
    parser.add_argument(
        "--batch-size",
        type=int,
        default=100,
        help="Number of posts to process per Supabase fetch (default: %(default)s)",
    )
    parser.add_argument(
        "--max-posts",
        type=int,
        default=None,
        help="Optional limit on number of posts to backfill.",
    )
    parser.add_argument(
        "--model-name",
        default=None,
        help="Override embeddings model name (defaults to config embeddings.model_name).",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Compute text but do not write back to Supabase.",
    )
    parser.add_argument(
        "--log-level",
        default="INFO",
        help="Logging level (default: %(default)s).",
    )
    return parser.parse_args()


def _ensure_supabase_enabled(cfg: AppConfig) -> None:
    if not (cfg.supabase.enabled and cfg.supabase.url and cfg.supabase.key):
        raise RuntimeError("Supabase must be enabled and configured to run backfill.")


def _fetch_posts_batch(
    client: Any, offset: int, batch_size: int
) -> list[dict[str, Any]]:
    response = (
        client.table("posts")
        .select("*")
        .order("retrieved_at", desc=False)
        .range(offset, offset + batch_size - 1)
        .execute()
    )
    data = getattr(response, "data", None)
    if data is None:
        data = response.get("data") if isinstance(response, dict) else None
    return data or []


def _fetch_comments_for_post(
    client: Any,
    post_id: str,
    *,
    page_size: int,
    max_depth: int,
    max_comments: int,
) -> list[dict[str, Any]]:
    comments: list[dict[str, Any]] = []
    after_created: str | None = None
    after_id: str | None = None
    while len(comments) < max_comments:
        limit = min(page_size, max_comments - len(comments))
        payload = {
            "p_link_id": post_id,
            "p_after_created": after_created,
            "p_after_id": after_id,
            "p_limit": limit,
            "p_max_depth": max_depth,
        }
        response = client.rpc("fetch_comments_page", payload).execute()
        data = getattr(response, "data", None)
        if data is None and isinstance(response, dict):
            data = response.get("data")
        batch = data or []
        if not batch:
            break
        comments.extend(batch)
        if len(comments) >= max_comments:
            comments = comments[:max_comments]
            break
        last = batch[-1]
        after_created = last.get("created_utc")
        after_id = last.get("id")
        if len(batch) < limit:
            break
    return comments


def _fetch_comments_for_posts(
    client: Any,
    post_ids: list[str],
    *,
    page_size: int,
    max_depth: int,
    max_comments: int,
) -> dict[str, list[dict[str, Any]]]:
    results: dict[str, list[dict[str, Any]]] = {}
    for post_id in post_ids:
        results[post_id] = _fetch_comments_for_post(
            client,
            post_id,
            page_size=page_size,
            max_depth=max_depth,
            max_comments=max_comments,
        )
    return results


def _fetch_runs_for_posts(client: Any, post_ids: list[str]) -> dict[str, str | None]:
    if not post_ids:
        return {}
    rp_resp = (
        client.table("runs_posts")
        .select("run_id, post_id")
        .in_("post_id", post_ids)
        .execute()
    )
    rp_data = getattr(rp_resp, "data", None)
    if rp_data is None and isinstance(rp_resp, dict):
        rp_data = rp_resp.get("data")
    if not rp_data:
        return {}

    post_to_runs: dict[str, set[str]] = defaultdict(set)
    for row in rp_data:
        post_id = row.get("post_id")
        run_id = row.get("run_id")
        if isinstance(post_id, str) and isinstance(run_id, str):
            post_to_runs[post_id].add(run_id)

    all_runs = {rid for runs in post_to_runs.values() for rid in runs}
    if not all_runs:
        return {}

    runs_resp = (
        client.table("runs")
        .select("run_id, started_at")
        .in_("run_id", list(all_runs))
        .execute()
    )
    runs_data = getattr(runs_resp, "data", None)
    if runs_data is None and isinstance(runs_resp, dict):
        runs_data = runs_resp.get("data")

    run_started_at: dict[str, float] = {}
    if runs_data:
        for row in runs_data:
            run_id = row.get("run_id")
            started_at = row.get("started_at")
            if isinstance(run_id, str):
                try:
                    run_started_at[run_id] = float(started_at or 0.0)
                except (TypeError, ValueError):
                    run_started_at[run_id] = 0.0

    result: dict[str, str | None] = {}
    for post_id, run_ids in post_to_runs.items():
        if not run_ids:
            result[post_id] = None
            continue
        best_run = max(run_ids, key=lambda rid: run_started_at.get(rid, float("-inf")))
        result[post_id] = best_run
    return result


def backfill_embeddings(args: argparse.Namespace) -> None:
    logging.basicConfig(level=getattr(logging, args.log_level.upper(), logging.INFO))
    cfg = load_config(args.config)
    _ensure_supabase_enabled(cfg)

    handle = make_supabase(cfg.supabase.url, cfg.supabase.key, cfg.supabase.schema)
    supabase_client = handle.client
    embeddings_cfg = cfg.embeddings
    if args.model_name:
        embeddings_cfg = replace(embeddings_cfg, model_name=args.model_name)
    if not embeddings_cfg.enabled:
        raise RuntimeError("Embeddings must be enabled in config to run backfill.")

    model_name = embeddings_cfg.model_name
    max_depth = embeddings_cfg.max_depth
    max_comments = embeddings_cfg.max_comments
    if cfg.embeddings.pilot_run:
        logging.info("Embeddings pilot mode enabled: writing to %s", cfg.embeddings.table)

    embedding_client = create_embedding_client(embeddings_cfg, allow_disabled=True)
    if embedding_client is None:
        raise RuntimeError("Embedding client could not be constructed.")

    logging.info(
        "Embedding client ready provider=%s model=%s batch=%s dims=%s",
        embeddings_cfg.provider,
        model_name,
        embeddings_cfg.batch_size,
        getattr(embedding_client, "dimensions", None),
    )

    offset = 0
    processed_posts = 0
    total_upserted = 0

    while True:
        if args.max_posts is not None and processed_posts >= args.max_posts:
            break

        remaining = None
        if args.max_posts is not None:
            remaining = max(args.max_posts - processed_posts, 0)
            if remaining == 0:
                break

        batch_size = args.batch_size
        if remaining is not None:
            batch_size = min(batch_size, remaining)

        posts = _fetch_posts_batch(supabase_client, offset, batch_size)
        if not posts:
            logging.info("No more posts found; stopping at offset %s", offset)
            break

        logging.info("Fetched %s posts starting at offset %s", len(posts), offset)
        offset += len(posts)
        processed_posts += len(posts)

        post_ids = [
            str(post.get("id"))
            for post in posts
            if isinstance(post.get("id"), str) and post.get("id")
        ]
        comments_by_post = _fetch_comments_for_posts(
            supabase_client,
            post_ids,
            page_size=max_comments,
            max_depth=max_depth,
            max_comments=max_comments,
        )
        total_comments = sum(len(v) for v in comments_by_post.values())
        logging.info("Fetched %s comments for batch", total_comments)

        runs_by_post = _fetch_runs_for_posts(supabase_client, post_ids)

        contexts: list[tuple[dict[str, Any], list[dict[str, Any]], str | None, str]] = []
        texts: list[str] = []
        for post in posts:
            post_id = post.get("id")
            if not isinstance(post_id, str) or not post_id:
                continue
            comments = comments_by_post.get(post_id, [])
            thread_text = build_post_thread_text(
                post,
                comments,
                max_depth=max_depth,
                max_comments=max_comments,
                max_chars=embeddings_cfg.max_chars,
            )
            contexts.append(
                (
                    post,
                    comments,
                    runs_by_post.get(post_id),
                    thread_text,
                )
            )
            texts.append(thread_text)

        if not contexts:
            continue

        vectors = embedding_client.embed_texts(texts)

        if args.dry_run:
            logging.info(
                "Dry run: prepared %s embeddings, skipping upsert.",
                len(vectors),
            )
            continue

        for (post, comments, run_id, thread_text), vector in zip(contexts, vectors):
            row = build_embedding_row(
                post,
                comments,
                run_id=run_id,
                model_name=model_name,
                embedding_client=None,
                max_depth=max_depth,
                max_comments=max_comments,
                max_chars=embeddings_cfg.max_chars,
                vector=vector,
                thread_text=thread_text,
            )
            upsert_post_embeddings_table(handle, embeddings_cfg.table, [row])
            total_upserted += 1
        logging.info("Upserted %s embeddings (total=%s)", len(vectors), total_upserted)

    logging.info(
        "Backfill complete. processed_posts=%s total_upserted=%s",
        processed_posts,
        total_upserted,
    )


def main() -> None:
    args = parse_args()
    backfill_embeddings(args)


if __name__ == "__main__":
    main()

