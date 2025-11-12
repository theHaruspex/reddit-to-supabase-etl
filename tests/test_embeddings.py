from __future__ import annotations

from reddit_researcher.core.embeddings import (
    HashingEmbeddingClient,
    build_embedding_row,
    build_post_thread_text,
)


def make_post() -> dict[str, object]:
    return {
        "id": "abc123",
        "title": "Sample Title",
        "url": "https://example.com/post",
        "selftext": "This is a sample selftext for the post.",
    }


def make_comments() -> list[dict[str, object]]:
    return [
        {
            "id": "c1",
            "link_id": "abc123",
            "parent_id": "t3_abc123",
            "author": "alpha",
            "body": "Top comment",
            "score": 10,
            "depth": 0,
        },
        {
            "id": "c2",
            "link_id": "abc123",
            "parent_id": "t1_c1",
            "author": "beta",
            "body": "Reply level 1",
            "score": 5,
            "depth": 1,
        },
        {
            "id": "c3",
            "link_id": "abc123",
            "parent_id": "t1_c2",
            "author": "gamma",
            "body": "Reply level 2",
            "score": 3,
            "depth": 2,
        },
        {
            "id": "c4",
            "link_id": "abc123",
            "parent_id": "t1_c1",
            "author": "delta",
            "body": "Higher score reply",
            "score": 20,
            "depth": 1,
        },
    ]


def test_build_post_thread_text_includes_post_metadata() -> None:
    text = build_post_thread_text(make_post(), make_comments(), max_comments=4)
    assert "Title: Sample Title" in text
    assert "URL: https://example.com/post" in text
    assert "Selftext:" in text
    assert "Top comment" in text
    # Ensure higher score reply comes first
    assert text.index("Higher score reply") < text.index("Reply level 1")


def test_build_post_thread_text_honors_comment_limits() -> None:
    text = build_post_thread_text(make_post(), make_comments(), max_comments=2)
    comment_lines = text.count("Comment by u/")
    reply_lines = text.count("Reply by u/")
    assert comment_lines + reply_lines == 2


def test_build_post_thread_text_honors_depth_limit() -> None:
    text = build_post_thread_text(make_post(), make_comments(), max_depth=1, max_comments=10)
    assert "Reply level 2" not in text


def test_build_embedding_row_returns_expected_fields() -> None:
    client = HashingEmbeddingClient(dim=8)
    row = build_embedding_row(
        make_post(),
        make_comments(),
        run_id="run-1",
        model_name="test-model",
        embedding_client=client,
        max_depth=2,
        max_comments=3,
        max_chars=500,
    )
    assert row["post_id"] == "abc123"
    assert row["run_id"] == "run-1"
    assert row["model"] == "test-model"
    assert row["kind"] == "post_with_thread"
    assert isinstance(row["text_for_embedding"], str)
    assert len(row["embedding"]) == 8

