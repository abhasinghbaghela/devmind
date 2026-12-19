from google import genai
from google.genai import types

from app.core.config import get_gemini_api_key
from app.models.code_chunk import EMBEDDING_DIMENSIONS

DEFAULT_EMBEDDING_MODEL = "gemini-embedding-001"
EMBEDDING_BATCH_SIZE = 50
EMBEDDING_HTTP_TIMEOUT_MS = 25_000


class EmbeddingError(RuntimeError):
    """Raised when generating vector embeddings fails."""


def _create_client(api_key: str) -> genai.Client:
    """Create a Gemini client with fast-fail retry options (skip SDK stalls on 429)."""
    http_options = types.HttpOptions(
        timeout=EMBEDDING_HTTP_TIMEOUT_MS,
        retry_options=types.HttpRetryOptions(
            attempts=2,
            initial_delay=0.2,
            max_delay=0.4,
            http_status_codes=[500, 502, 504],
        ),
    )
    try:
        return genai.Client(api_key=api_key, http_options=http_options)
    except TypeError:
        return genai.Client(api_key=api_key)


def embed_texts(
    texts: list[str],
    task_type: str = "RETRIEVAL_DOCUMENT",
) -> list[list[float]]:
    """Generate 768-dimensional Gemini embeddings for a list of code or query strings."""
    if not texts:
        return []

    try:
        client = _create_client(get_gemini_api_key())
    except RuntimeError as exc:
        raise EmbeddingError(str(exc)) from exc

    all_vectors: list[list[float]] = []

    for start in range(0, len(texts), EMBEDDING_BATCH_SIZE):
        batch = texts[start : start + EMBEDDING_BATCH_SIZE]
        try:
            response = client.models.embed_content(
                model=DEFAULT_EMBEDDING_MODEL,
                contents=batch,
                config=types.EmbedContentConfig(
                    task_type=task_type,
                    output_dimensionality=EMBEDDING_DIMENSIONS,
                ),
            )
        except Exception as exc:
            raise EmbeddingError(f"Gemini embedding request failed: {exc}") from exc

        embeddings = response.embeddings or []
        if len(embeddings) != len(batch):
            raise EmbeddingError(
                f"Expected {len(batch)} embeddings, got {len(embeddings)}"
            )

        for item in embeddings:
            values = list(item.values or [])
            if len(values) != EMBEDDING_DIMENSIONS:
                raise EmbeddingError(
                    f"Expected {EMBEDDING_DIMENSIONS}-dim vector, got {len(values)}"
                )
            all_vectors.append(values)

    return all_vectors


def embed_query(query: str) -> list[float]:
    """Generate a single 768-dimensional embedding tuned for search queries."""
    cleaned = query.strip()
    if not cleaned:
        raise EmbeddingError("Search query cannot be empty")
    return embed_texts([cleaned], task_type="RETRIEVAL_QUERY")[0]
