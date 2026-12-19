import pytest
from fastapi.testclient import TestClient

from app.models.code_chunk import EMBEDDING_DIMENSIONS
from app.services.git_service import ClonedRepoSnapshot, RepoFileData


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


def test_architecture_graph_cycles_hotspots_and_summary_cache(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Computes graph edges, cycles, hotspots, and caches AI architecture summary."""
    snapshot = ClonedRepoSnapshot(
        branch="main",
        commit_sha="9" * 40,
        files=[
            RepoFileData(
                path="app/main.py",
                language="python",
                loc=4,
                content="from app.a import fn_a\n\ndef run():\n    return fn_a()\n",
            ),
            RepoFileData(
                path="app/a.py",
                language="python",
                loc=5,
                content="from app.b import fn_b\n\ndef fn_a():\n    if True:\n        return fn_b()\n",
            ),
            RepoFileData(
                path="app/b.py",
                language="python",
                loc=4,
                content="from app.a import fn_a\n\ndef fn_b():\n    return 1\n",
            ),
        ],
    )
    monkeypatch.setattr(
        "app.services.ingestion_service.clone_and_scan_repository",
        lambda _url: snapshot,
    )
    monkeypatch.setattr(
        "app.services.ingestion_service.embed_texts",
        lambda texts, task_type="RETRIEVAL_DOCUMENT": [
            [0.1] * EMBEDDING_DIMENSIONS for _ in texts
        ],
    )

    llm_calls = 0

    def fake_stream(_sys: str, _usr: str):
        nonlocal llm_calls
        llm_calls += 1
        yield f"Architecture overview #{llm_calls}"

    monkeypatch.setattr("app.api.architecture.stream_rag_answer", fake_stream)

    headers = _register_and_login(client, "arch@example.com")
    repo_id = client.post(
        "/api/repositories",
        json={"github_url": "https://github.com/example/arch_demo"},
        headers=headers,
    ).json()["id"]

    # Unanalyzed repo returns 400
    assert client.get(f"/api/repositories/{repo_id}/architecture", headers=headers).status_code == 400

    assert client.post(f"/api/repositories/{repo_id}/analyze", headers=headers).status_code == 202

    arch_res = client.get(f"/api/repositories/{repo_id}/architecture", headers=headers)
    assert arch_res.status_code == 200
    arch = arch_res.json()

    assert arch["total_files"] == 3
    assert arch["total_edges"] == 3
    assert arch["language_breakdown"] == {"python": 3}
    assert len(arch["cycles"]) == 1
    assert set(arch["cycles"][0]) == {"app/a.py", "app/b.py"}
    assert "flowchart LR" in arch["mermaid_diagram"]
    assert arch["hotspots"][0]["path"] == "app/a.py"
    assert arch["hotspots"][0]["in_degree"] == 2
    assert arch["architecture_summary"] is None

    # First summary call hits LLM and caches result in PostgreSQL
    s1 = client.post(f"/api/repositories/{repo_id}/architecture/summary", headers=headers)
    assert s1.status_code == 200
    assert s1.json()["architecture_summary"] == "Architecture overview #1"
    assert llm_calls == 1

    # Second call uses cache (no extra LLM call)
    s2 = client.post(f"/api/repositories/{repo_id}/architecture/summary", headers=headers)
    assert s2.json()["architecture_summary"] == "Architecture overview #1"
    assert llm_calls == 1

    # refresh=true bypasses cache
    s3 = client.post(
        f"/api/repositories/{repo_id}/architecture/summary?refresh=true",
        headers=headers,
    )
    assert s3.json()["architecture_summary"] == "Architecture overview #2"
    assert llm_calls == 2

    # Interactive graph endpoint returns depths, cycle flags, symbols, and resolved call edges
    graph_res = client.get(f"/api/repositories/{repo_id}/graph", headers=headers)
    assert graph_res.status_code == 200
    graph = graph_res.json()
    assert graph["total_files"] == 3
    assert graph["total_import_edges"] == 3
    assert graph["total_call_edges"] >= 2

    nodes_by_path = {n["path"]: n for n in graph["nodes"]}
    assert nodes_by_path["app/main.py"]["depth"] == 0
    assert nodes_by_path["app/main.py"]["in_cycle"] is False
    assert nodes_by_path["app/a.py"]["in_cycle"] is True
    assert nodes_by_path["app/a.py"]["symbols"][0]["name"] == "fn_a"

    call_pairs = {
        (c["source_path"], c["caller_name"], c["target_path"], c["callee_name"])
        for c in graph["call_edges"]
    }
    assert ("app/main.py", "run", "app/a.py", "fn_a") in call_pairs
    assert ("app/a.py", "fn_a", "app/b.py", "fn_b") in call_pairs


def test_architecture_enforces_ownership(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Another user gets 404 when requesting architecture or summary for Alice's repo."""
    monkeypatch.setattr(
        "app.services.ingestion_service.clone_and_scan_repository",
        lambda _url: ClonedRepoSnapshot("main", "8" * 40, [RepoFileData("a.py", "python", 1, "x = 1\n")]),
    )
    monkeypatch.setattr(
        "app.services.ingestion_service.embed_texts",
        lambda texts, task_type="RETRIEVAL_DOCUMENT": [[0.1] * EMBEDDING_DIMENSIONS for _ in texts],
    )

    alice = _register_and_login(client, "alice_arch@example.com")
    bob = _register_and_login(client, "bob_arch@example.com")

    repo_id = client.post(
        "/api/repositories",
        json={"github_url": "https://github.com/example/arch_iso"},
        headers=alice,
    ).json()["id"]
    client.post(f"/api/repositories/{repo_id}/analyze", headers=alice)

    assert client.get(f"/api/repositories/{repo_id}/architecture", headers=bob).status_code == 404
    assert client.post(f"/api/repositories/{repo_id}/architecture/summary", headers=bob).status_code == 404
    assert client.get(f"/api/repositories/{repo_id}/graph", headers=bob).status_code == 404
