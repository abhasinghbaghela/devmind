from types import SimpleNamespace

import pytest

from app.models.code_chunk import EMBEDDING_DIMENSIONS
from app.services.embedding_service import EmbeddingError, embed_query, embed_texts


def test_embed_texts_batches_requests_and_passes_config(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Splits large inputs into batches of 50 and passes 768-dim config."""
    monkeypatch.setenv("GEMINI_API_KEY", "test-gemini-key")
    recorded_batches: list[tuple[int, str, int]] = []

    class FakeModels:
        def embed_content(self, model: str, contents: list[str], config) -> SimpleNamespace:
            recorded_batches.append(
                (len(contents), config.task_type, config.output_dimensionality)
            )
            return SimpleNamespace(
                embeddings=[
                    SimpleNamespace(values=[0.1] * EMBEDDING_DIMENSIONS)
                    for _ in contents
                ]
            )

    class FakeClient:
        def __init__(self, api_key: str) -> None:
            self.api_key = api_key
            self.models = FakeModels()

    monkeypatch.setattr("app.services.embedding_service.genai.Client", FakeClient)

    vectors = embed_texts([f"chunk_{i}" for i in range(55)], task_type="RETRIEVAL_DOCUMENT")

    assert len(vectors) == 55
    assert len(vectors[0]) == EMBEDDING_DIMENSIONS
    assert recorded_batches == [
        (50, "RETRIEVAL_DOCUMENT", EMBEDDING_DIMENSIONS),
        (5, "RETRIEVAL_DOCUMENT", EMBEDDING_DIMENSIONS),
    ]


def test_embed_query_uses_retrieval_query_task_and_rejects_blank(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """embed_query sends RETRIEVAL_QUERY task_type and rejects empty strings."""
    with pytest.raises(EmbeddingError, match="cannot be empty"):
        embed_query("   ")

    monkeypatch.setenv("GEMINI_API_KEY", "test-gemini-key")
    seen_task_types: list[str] = []

    class FakeModels:
        def embed_content(self, model: str, contents: list[str], config) -> SimpleNamespace:
            seen_task_types.append(config.task_type)
            return SimpleNamespace(
                embeddings=[SimpleNamespace(values=[0.2] * EMBEDDING_DIMENSIONS)]
            )

    class FakeClient:
        def __init__(self, api_key: str) -> None:
            self.models = FakeModels()

    monkeypatch.setattr("app.services.embedding_service.genai.Client", FakeClient)

    vec = embed_query("how does jwt work?")
    assert len(vec) == EMBEDDING_DIMENSIONS
    assert seen_task_types == ["RETRIEVAL_QUERY"]


def test_embed_texts_raises_on_dimension_mismatch(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Fails loudly if the provider returns an unexpected vector dimension."""
    monkeypatch.setenv("GEMINI_API_KEY", "test-gemini-key")

    class FakeModels:
        def embed_content(self, model: str, contents: list[str], config) -> SimpleNamespace:
            return SimpleNamespace(embeddings=[SimpleNamespace(values=[0.1, 0.2])])

    class FakeClient:
        def __init__(self, api_key: str) -> None:
            self.models = FakeModels()

    monkeypatch.setattr("app.services.embedding_service.genai.Client", FakeClient)

    with pytest.raises(EmbeddingError, match="768-dim"):
        embed_texts(["def x(): pass"])
