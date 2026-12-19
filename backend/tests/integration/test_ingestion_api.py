import pytest
from fastapi.testclient import TestClient

from app.models.code_chunk import EMBEDDING_DIMENSIONS
from app.services.embedding_service import EmbeddingError
from app.services.git_service import ClonedRepoSnapshot, GitCloneError, RepoFileData


@pytest.fixture(autouse=True)
def mock_embeddings(monkeypatch: pytest.MonkeyPatch) -> None:
    """Stub Gemini embeddings in offline API tests so tests never spend API quota."""
    monkeypatch.setattr(
        "app.services.ingestion_service.embed_texts",
        lambda texts, task_type="RETRIEVAL_DOCUMENT": [
            [0.1] * EMBEDDING_DIMENSIONS for _ in texts
        ],
    )


def _register_and_login(client: TestClient, email: str) -> dict[str, str]:
    """Create a user, log in, and return Authorization headers."""
    client.post(
        "/api/auth/register",
        json={"email": email, "password": "password123"},
    )
    login_res = client.post(
        "/api/auth/login",
        json={"email": email, "password": "password123"},
    )
    token = login_res.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_analyze_lists_files_and_returns_symbol_details(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Analyzing a repo stores commit metadata, files, and AST symbols cleanly."""
    fake_snapshot = ClonedRepoSnapshot(
        branch="main",
        commit_sha="a" * 40,
        files=[
            RepoFileData(
                path="app/main.py",
                language="python",
                loc=3,
                content="def greet():\n    return 'hello'\n",
            ),
            RepoFileData(
                path="src/App.tsx",
                language="tsx",
                loc=3,
                content="export function App() {\n  return <div />;\n}\n",
            ),
        ],
    )
    monkeypatch.setattr(
        "app.services.ingestion_service.clone_and_scan_repository",
        lambda _url: fake_snapshot,
    )

    headers = _register_and_login(client, "analyzer@example.com")
    repo_res = client.post(
        "/api/repositories",
        json={"github_url": "https://github.com/example/demo"},
        headers=headers,
    )
    repo_id = repo_res.json()["id"]

    analyze_res = client.post(
        f"/api/repositories/{repo_id}/analyze",
        headers=headers,
    )
    assert analyze_res.status_code == 202
    job_id = analyze_res.json()["id"]

    job_res = client.get(f"/api/jobs/{job_id}", headers=headers)
    assert job_res.status_code == 200
    job = job_res.json()
    assert job["status"] == "completed"
    assert job["progress_pct"] == 100
    assert job["files_indexed"] == 2
    assert job["symbols_indexed"] == 2
    assert job["chunks_indexed"] == 2

    repo_state = client.get(f"/api/repositories/{repo_id}", headers=headers).json()
    assert repo_state["status"] == "ready"
    assert repo_state["default_branch"] == "main"
    assert repo_state["commit_sha"] == "a" * 40

    files_res = client.get(f"/api/repositories/{repo_id}/files", headers=headers)
    assert files_res.status_code == 200
    files = files_res.json()
    assert [f["path"] for f in files] == ["app/main.py", "src/App.tsx"]
    assert "content" not in files[0]

    detail_res = client.get(
        f"/api/repositories/{repo_id}/files/{files[0]['id']}",
        headers=headers,
    )
    assert detail_res.status_code == 200
    detail = detail_res.json()
    assert "def greet():" in detail["content"]
    assert detail["symbols"][0]["name"] == "greet"
    assert detail["symbols"][0]["symbol_type"] == "function"


def test_reanalyze_replaces_previous_snapshot(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Re-analyzing replaces prior files and symbols without duplicate key errors."""
    snapshots = [
        ClonedRepoSnapshot(
            branch="main",
            commit_sha="1" * 40,
            files=[RepoFileData("a.py", "python", 1, "def old_fn(): pass\n")],
        ),
        ClonedRepoSnapshot(
            branch="main",
            commit_sha="2" * 40,
            files=[RepoFileData("a.py", "python", 1, "def new_fn(): pass\n")],
        ),
    ]
    monkeypatch.setattr(
        "app.services.ingestion_service.clone_and_scan_repository",
        lambda _url: snapshots.pop(0),
    )

    headers = _register_and_login(client, "reanalyze@example.com")
    repo_id = client.post(
        "/api/repositories",
        json={"github_url": "https://github.com/example/reanalyze"},
        headers=headers,
    ).json()["id"]

    first = client.post(f"/api/repositories/{repo_id}/analyze", headers=headers)
    second = client.post(f"/api/repositories/{repo_id}/analyze", headers=headers)

    assert first.status_code == 202
    assert second.status_code == 202
    repo_state = client.get(f"/api/repositories/{repo_id}", headers=headers).json()
    assert repo_state["commit_sha"] == "2" * 40

    files = client.get(f"/api/repositories/{repo_id}/files", headers=headers).json()
    assert len(files) == 1
    detail = client.get(
        f"/api/repositories/{repo_id}/files/{files[0]['id']}",
        headers=headers,
    ).json()
    assert [s["name"] for s in detail["symbols"]] == ["new_fn"]


def test_analyze_clone_failure_marks_failed_and_returns_502(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A GitCloneError marks the repository failed with an error_message and returns 502."""

    def fail_clone(_url: str) -> ClonedRepoSnapshot:
        raise GitCloneError("fatal: repository not found")

    monkeypatch.setattr(
        "app.services.ingestion_service.clone_and_scan_repository",
        fail_clone,
    )

    headers = _register_and_login(client, "fail@example.com")
    repo_id = client.post(
        "/api/repositories",
        json={"github_url": "https://github.com/example/missing"},
        headers=headers,
    ).json()["id"]

    res = client.post(f"/api/repositories/{repo_id}/analyze", headers=headers)
    assert res.status_code == 202
    job = client.get(f"/api/jobs/{res.json()['id']}", headers=headers).json()
    assert job["status"] == "failed"
    assert "repository not found" in job["error_message"]

    repo_state = client.get(f"/api/repositories/{repo_id}", headers=headers).json()
    assert repo_state["status"] == "failed"
    assert "repository not found" in repo_state["error_message"]


def test_code_explorer_enforces_ownership(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Another user cannot analyze or read files of a repo they do not own."""
    monkeypatch.setattr(
        "app.services.ingestion_service.clone_and_scan_repository",
        lambda _url: ClonedRepoSnapshot("main", "c" * 40, [RepoFileData("x.py", "python", 1, "def x(): pass")]),
    )

    alice = _register_and_login(client, "alice_exp@example.com")
    bob = _register_and_login(client, "bob_exp@example.com")

    repo_id = client.post(
        "/api/repositories",
        json={"github_url": "https://github.com/example/private_check"},
        headers=alice,
    ).json()["id"]

    client.post(f"/api/repositories/{repo_id}/analyze", headers=alice)
    file_id = client.get(f"/api/repositories/{repo_id}/files", headers=alice).json()[0]["id"]

    assert client.post(f"/api/repositories/{repo_id}/analyze", headers=bob).status_code == 404
    assert client.get(f"/api/repositories/{repo_id}/files", headers=bob).status_code == 404
    assert client.get(f"/api/repositories/{repo_id}/files/{file_id}", headers=bob).status_code == 404


def test_embedding_failure_indexes_ast_gracefully_without_vectors(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """When Gemini embeddings hit quota, AST/graph/keyword indexing still succeeds."""
    monkeypatch.setattr(
        "app.services.ingestion_service.clone_and_scan_repository",
        lambda _url: ClonedRepoSnapshot("main", "d" * 40, [RepoFileData("ok.py", "python", 1, "def ok(): pass")]),
    )

    headers = _register_and_login(client, "embed_fail@example.com")
    repo_id = client.post(
        "/api/repositories",
        json={"github_url": "https://github.com/example/embed_fail"},
        headers=headers,
    ).json()["id"]

    # First run succeeds with vectors
    assert client.post(f"/api/repositories/{repo_id}/analyze", headers=headers).status_code == 202

    # Second run hits Gemini embedding quota -> completes gracefully in AST+keyword mode
    def fail_embed(_texts, **_kwargs):
        raise EmbeddingError("Quota exceeded")

    monkeypatch.setattr("app.services.ingestion_service.embed_texts", fail_embed)
    degraded_res = client.post(f"/api/repositories/{repo_id}/analyze", headers=headers)
    assert degraded_res.status_code == 202
    job = client.get(f"/api/jobs/{degraded_res.json()['id']}", headers=headers).json()
    assert job["status"] == "completed"
    assert job["files_indexed"] == 1
    assert job["chunks_indexed"] == 1

    repo_state = client.get(f"/api/repositories/{repo_id}", headers=headers).json()
    assert repo_state["status"] == "ready"
    assert "vector embeddings skipped" in repo_state["error_message"]
    assert "Quota exceeded" in repo_state["error_message"]

    # Files, AST, and keyword search remain fully accessible
    files = client.get(f"/api/repositories/{repo_id}/files", headers=headers).json()
    assert len(files) == 1
    assert files[0]["path"] == "ok.py"

    search_res = client.post(
        f"/api/repositories/{repo_id}/search",
        json={"query": "ok"},
        headers=headers,
    )
    assert search_res.status_code == 200
    assert search_res.json()["results"][0]["match_type"] == "keyword"


def test_async_job_queuing_idempotency_and_job_isolation(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Enqueuing returns 202 queued immediately, deduplicates active jobs, and isolates users."""
    enqueued_jobs: list[str] = []
    monkeypatch.setattr(
        "app.api.files.analyze_repository_task.delay",
        lambda job_id: enqueued_jobs.append(job_id),
    )

    alice = _register_and_login(client, "alice_job@example.com")
    bob = _register_and_login(client, "bob_job@example.com")

    repo_id = client.post(
        "/api/repositories",
        json={"github_url": "https://github.com/example/async_queue"},
        headers=alice,
    ).json()["id"]

    first = client.post(f"/api/repositories/{repo_id}/analyze", headers=alice)
    assert first.status_code == 202
    job_id = first.json()["id"]
    assert first.json()["status"] == "queued"
    assert first.json()["progress_pct"] == 0
    assert enqueued_jobs == [job_id]

    # Duplicate analyze click while queued returns the same active job
    second = client.post(f"/api/repositories/{repo_id}/analyze", headers=alice)
    assert second.status_code == 202
    assert second.json()["id"] == job_id
    assert len(enqueued_jobs) == 1

    # Bob cannot inspect Alice's job or repo jobs
    assert client.get(f"/api/jobs/{job_id}", headers=bob).status_code == 404
    assert client.get(f"/api/repositories/{repo_id}/jobs", headers=bob).status_code == 404


def test_analyze_inprocess_worker_mode_uses_background_tasks(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Runs ingestion via FastAPI BackgroundTasks without Redis when ASYNC_WORKER_MODE=inprocess."""
    monkeypatch.setenv("ASYNC_WORKER_MODE", "inprocess")
    executed: list[str] = []
    monkeypatch.setattr(
        "app.api.files.execute_ingestion_job",
        lambda job_id: executed.append(job_id),
    )

    headers = _register_and_login(client, "inproc@example.com")
    repo_id = client.post(
        "/api/repositories",
        json={"github_url": "https://github.com/example/inproc_demo"},
        headers=headers,
    ).json()["id"]

    res = client.post(f"/api/repositories/{repo_id}/analyze", headers=headers)
    assert res.status_code == 202
    assert executed == [res.json()["id"]]
