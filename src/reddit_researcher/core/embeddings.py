from __future__ import annotations

from collections import defaultdict, deque
from collections.abc import Mapping, Sequence
from typing import Any, Protocol

import hashlib


MAX_SELF_TEXT_CHARS = 4000
INDENT_STEP = 2


def _as_text(value: Any) -> str:
    if value is None:
        return ""
    return str(value).strip()


def _full_comment_id(comment_id: str) -> str:
    return comment_id if comment_id.startswith("t1_") else f"t1_{comment_id}"


def _score(comment: Mapping[str, Any]) -> int:
    try:
        return int(comment.get("score", 0) or 0)
    except Exception:
        return 0


def _depth(comment: Mapping[str, Any]) -> int:
    try:
        return int(comment.get("depth", 0) or 0)
    except Exception:
        return 0


def build_post_thread_text(
    post: Mapping[str, Any],
    comments: Sequence[Mapping[str, Any]],
    *,
    max_depth: int = 3,
    max_comments: int = 50,
) -> str:
    """
    Build a text blob summarising a post and its discussion for embeddings.
    """

    post_id = _as_text(post.get("id"))
    if not post_id:
        raise ValueError("post.id is required to build embedding text")

    lines: list[str] = []
    title = _as_text(post.get("title"))
    if title:
        lines.append(f"Title: {title}")

    url = _as_text(post.get("url"))
    if url:
        lines.append(f"URL: {url}")

    selftext = _as_text(post.get("selftext"))
    if selftext:
        if len(selftext) > MAX_SELF_TEXT_CHARS:
            truncated = selftext[: MAX_SELF_TEXT_CHARS - 3].rstrip() + "..."
        else:
            truncated = selftext
        lines.append("Selftext:")
        lines.append(truncated)

    # Prepare comment lookup
    accepted_link_ids = {post_id, f"t3_{post_id}"}
    filtered = [
        c
        for c in comments
        if _as_text(c.get("link_id")) in accepted_link_ids and _depth(c) <= max_depth
    ]

    if not filtered:
        return "\n".join(lines)

    children: dict[str, list[Mapping[str, Any]]] = defaultdict(list)
    for comment in filtered:
        parent_id = _as_text(comment.get("parent_id"))
        children[parent_id].append(comment)

    for siblings in children.values():
        siblings.sort(key=_score, reverse=True)

    lines.append("Comments:")

    total_emitted = 0
    queue: deque[tuple[Mapping[str, Any], int]] = deque()

    top_parent_key = f"t3_{post_id}"
    for top_comment in children.get(top_parent_key, []):
        queue.append((top_comment, 0))

    while queue and total_emitted < max_comments:
        comment, depth = queue.popleft()
        current_depth = min(depth, max_depth)

        indent = " " * (INDENT_STEP * current_depth)
        author = _as_text(comment.get("author")) or "[deleted]"
        score = _score(comment)
        body = _as_text(comment.get("body"))
        if body:
            body_lines = [indent + line for line in body.splitlines() if line.strip() or line == ""]
            body_text = "\n".join(body_lines)
        else:
            body_text = indent + "[no text]"

        lines.append(
            f"{indent}Comment by u/{author} (score: {score}, depth: {current_depth}):"
        )
        lines.append(body_text)

        total_emitted += 1
        if total_emitted >= max_comments:
            break

        child_parent_key = _full_comment_id(_as_text(comment.get("id")))
        child_items = children.get(child_parent_key, [])
        # Preserve sorted order while queuing
        for child in child_items:
            child_depth = current_depth + 1
            if child_depth > max_depth:
                continue
            queue.append((child, child_depth))

    return "\n".join(lines)


class EmbeddingClient(Protocol):
    def embed(self, text: str, *, model: str) -> list[float]:
        ...


class HashingEmbeddingClient:
    """
    Deterministic stub embedding client that hashes text into floats.
    """

    def __init__(self, dim: int = 64) -> None:
        self._dim = dim

    def embed(self, text: str, *, model: str) -> list[float]:  # noqa: ARG002
        digest = hashlib.sha256(text.encode("utf-8")).digest()
        repeats = (self._dim + len(digest) - 1) // len(digest)
        stream = (digest * repeats)[: self._dim]
        return [byte / 255.0 for byte in stream]


def build_embedding_row(
    post: Mapping[str, Any],
    comments: Sequence[Mapping[str, Any]],
    *,
    run_id: str | None,
    model_name: str,
    embedding_client: EmbeddingClient,
    max_depth: int,
    max_comments: int,
) -> dict[str, Any]:
    thread_text = build_post_thread_text(
        post,
        comments,
        max_depth=max_depth,
        max_comments=max_comments,
    )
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
        "embedding": embedding_client.embed(thread_text, model=model_name),
    }


__all__ = [
    "build_post_thread_text",
    "build_embedding_row",
    "EmbeddingClient",
    "HashingEmbeddingClient",
]

