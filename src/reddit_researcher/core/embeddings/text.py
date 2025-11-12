from __future__ import annotations

from collections import defaultdict, deque
from collections.abc import Mapping, Sequence
from typing import Any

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
    max_chars: int = MAX_SELF_TEXT_CHARS,
) -> str:
    """
    Build a deterministic text blob summarising a post and its discussion.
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

    accepted_link_ids = {post_id, f"t3_{post_id}"}
    filtered = [
        c
        for c in comments
        if _as_text(c.get("link_id")) in accepted_link_ids and _depth(c) <= max_depth
    ]

    if not filtered:
        return _truncate("\n".join(lines), max_chars)

    children: dict[str, list[Mapping[str, Any]]] = defaultdict(list)
    for comment in filtered:
        parent_id = _as_text(comment.get("parent_id"))
        children[parent_id].append(comment)

    for siblings in children.values():
        siblings.sort(key=_score, reverse=True)

    lines.append("--- COMMENTS ---")

    total_emitted = 0
    queue: deque[tuple[Mapping[str, Any], int]] = deque()

    top_parent_key = f"t3_{post_id}"
    for top_comment in children.get(top_parent_key, []):
        queue.append((top_comment, 0))

    while queue and total_emitted < max_comments:
        comment, depth = queue.popleft()
        current_depth = min(depth, max_depth)

        indent = " " * (INDENT_STEP * current_depth)
        prefix = "Comment" if current_depth == 0 else "Reply"
        author = _as_text(comment.get("author")) or "[deleted]"
        score = _score(comment)
        body = _as_text(comment.get("body")) or "[no text]"

        lines.append(
            f"{indent}{prefix} by u/{author} (score: {score}, depth: {current_depth}):"
        )
        body_lines = [
            indent + line if line else indent + ""
            for line in body.splitlines() or [""]
        ]
        lines.append("\n".join(body_lines))

        total_emitted += 1
        if total_emitted >= max_comments:
            break

        child_parent_key = _full_comment_id(_as_text(comment.get("id")))
        for child in children.get(child_parent_key, []):
            child_depth = current_depth + 1
            if child_depth > max_depth:
                continue
            queue.append((child, child_depth))

    return _truncate("\n".join(lines), max_chars)


def _truncate(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    return text[: limit - 3].rstrip() + "..."

