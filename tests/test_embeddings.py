from __future__ import annotations

from types import SimpleNamespace

from reddit_researcher.core.embeddings import (
    HashingEmbeddingClient,
    build_embedding_row,
    build_post_thread_text,
)
from reddit_researcher.core.embeddings.openai_client import OpenAIEmbeddingClient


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


def test_build_embedding_row_accepts_precomputed_vector() -> None:
    vector = [1.0, 2.0, 3.0]
    row = build_embedding_row(
        make_post(),
        make_comments(),
        run_id=None,
        model_name="test-model",
        embedding_client=None,
        max_depth=2,
        max_comments=3,
        max_chars=500,
        vector=vector,
        thread_text="cached",
    )
    assert row["embedding"] == vector
    assert row["text_for_embedding"] == "cached"


def test_openai_embedding_client_batches(monkeypatch) -> None:
    calls: list[tuple[str, list[str], dict[str, object]]] = []

    class DummyEmbeddingsAPI:
        def create(self, **kwargs: object) -> SimpleNamespace:
            calls.append((kwargs["model"], list(kwargs["input"]), kwargs))
            data = [
                SimpleNamespace(embedding=[float(idx), float(len(text))])
                for idx, text in enumerate(kwargs["input"])
            ]
            return SimpleNamespace(data=data)

    class DummyClient:
        def __init__(self, *args: object, **kwargs: object) -> None:
            self.embeddings = DummyEmbeddingsAPI()

    monkeypatch.setattr(
        "reddit_researcher.core.embeddings.openai_client.OpenAI",
        lambda *args, **kwargs: DummyClient(*args, **kwargs),
    )

    client = OpenAIEmbeddingClient(
        model="text-embedding-3-small",
        batch_size=2,
        max_retries=1,
        dimensions=1536,
    )
    vectors = client.embed_texts(["zero", "one", "two", "three", "four"])
    assert len(vectors) == 5
    assert all(len(vec) == 2 for vec in vectors)
    # two batches expected with batch_size=2 (third batch may have single element)
    models = {model for model, _, _ in calls}
    assert models == {"text-embedding-3-small"}
    assert calls[0][1] == ["zero", "one"]
    assert calls[0][2].get("dimensions") == 1536

