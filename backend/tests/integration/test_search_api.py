import pytest
from fastapi.testclient import TestClient

from app.models.code_chunk import EMBEDDING_DIMENSIONS
from app.services.git_service import ClonedRepoSnapshot, RepoFileData


def _basis_vector(hot_index: int) -> list[float]:
    """Build a deterministic unit vector pointing along one axis for cosine tests."""
    vec = [0.0] * EMBEDDING_DIMENSIONS
    vec[hot_index] = 1.0
    return vec


def _register_and_login(client: TestClient, email: str) -> dict[str, str]:
    client.post(
        "/api/auth/register",
        json={"email": email, "password": "password123"},
    )
    login_res = client.post(
        "/api/auth/login",
        json={"email": email, "password": "password123"},
    )
    return {"Authorization": f"Bearer {login_res.json()['access_token']}"}


def test_hybrid_search_ranks_pgvector_and_symbol_matches(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Indexes chunks into pgvector and verifies hybrid search ranks exact + semantic hits."""
    snapshot = ClonedRepoSnapshot(
        branch="main",
        commit_sha="e" * 40,
        files=[
            RepoFileData(
                path="auth.py",
                language="python",
                loc=4,
                content=(
                    "def verify_password(plain, hashed):\n"
                    "    return plain == hashed\n"
                    "def unrelated_helper():\n"
                    "    return 42\n"
                ),
            )
        ],
    )
    monkeypatch.setattr(
        "app.services.ingestion_service.clone_and_scan_repository",
        lambda _url: snapshot,
    )
    monkeypatch.setattr(
        "app.services.ingestion_service.embed_texts",
        lambda texts, task_type="RETRIEVAL_DOCUMENT": [
            _basis_vector(0) if "verify_password" in text else _basis_vector(1)
            for text in texts
        ],
    )
    monkeypatch.setattr(
        "app.services.search_service.embed_query",
        lambda _q: _basis_vector(0),
    )

    headers = _register_and_login(client, "searcher@example.com")
    repo_id = client.post(
        "/api/repositories",
        json={"github_url": "https://github.com/example/search_demo"},
        headers=headers,
    ).json()["id"]

    # Searching before analyzing returns 400
    pre_search = client.post(
        f"/api/repositories/{repo_id}/search",
        json={"query": "verify_password"},
        headers=headers,
    )
    assert pre_search.status_code == 400

    assert client.post(f"/api/repositories/{repo_id}/analyze", headers=headers).status_code == 202

    search_res = client.post(
        f"/api/repositories/{repo_id}/search",
        json={"query": "How does verify_password work?", "limit": 5},
        headers=headers,
    )
    assert search_res.status_code == 200
    results = search_res.json()["results"]
    assert len(results) == 2
    assert results[0]["symbol_name"] == "verify_password"
    assert results[0]["match_type"] == "hybrid"
    assert results[0]["file_path"] == "auth.py"


def test_search_enforces_ownership_and_validates_query(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Rejects blank queries (422) and hides repositories owned by other users (404)."""
    monkeypatch.setattr(
        "app.services.ingestion_service.clone_and_scan_repository",
        lambda _url: ClonedRepoSnapshot("main", "f" * 40, [RepoFileData("a.py", "python", 1, "def a(): pass")]),
    )
    monkeypatch.setattr(
        "app.services.ingestion_service.embed_texts",
        lambda texts, task_type="RETRIEVAL_DOCUMENT": [_basis_vector(0) for _ in texts],
    )

    alice = _register_and_login(client, "alice_search@example.com")
    bob = _register_and_login(client, "bob_search@example.com")

    repo_id = client.post(
        "/api/repositories",
        json={"github_url": "https://github.com/example/search_iso"},
        headers=alice,
    ).json()["id"]
    client.post(f"/api/repositories/{repo_id}/analyze", headers=alice)

    assert (
        client.post(
            f"/api/repositories/{repo_id}/search",
            json={"query": "   "},
            headers=alice,
        ).status_code
        == 422
    )
    assert (
        client.post(
            f"/api/repositories/{repo_id}/search",
            json={"query": "a"},
            headers=bob,
        ).status_code
        == 404
    )

    # Keyword search still succeeds even if query embedding hits Gemini quota
    def fail_query(_q: str):
        from app.services.embedding_service import EmbeddingError

        raise EmbeddingError("429 quota exceeded")

    monkeypatch.setattr("app.services.search_service.embed_query", fail_query)
    kw_res = client.post(
        f"/api/repositories/{repo_id}/search",
        json={"query": "pass"},
        headers=alice,
    )
    assert kw_res.status_code == 200
    assert kw_res.json()["results"][0]["match_type"] == "keyword"
