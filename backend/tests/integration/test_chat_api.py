import json

import pytest
from fastapi.testclient import TestClient

from app.models.code_chunk import EMBEDDING_DIMENSIONS
from app.services.git_service import ClonedRepoSnapshot, RepoFileData


def _basis_vector(idx: int) -> list[float]:
    vec = [0.0] * EMBEDDING_DIMENSIONS
    vec[idx] = 1.0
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


def _parse_sse_events(raw_text: str) -> list[tuple[str, object]]:
    events: list[tuple[str, object]] = []
    for block in raw_text.strip().split("\n\n"):
        if not block.strip():
            continue
        event_name = ""
        data_json = ""
        for line in block.splitlines():
            if line.startswith("event: "):
                event_name = line[len("event: ") :]
            elif line.startswith("data: "):
                data_json = line[len("data: ") :]
        if event_name and data_json:
            events.append((event_name, json.loads(data_json)))
    return events


def test_chat_streaming_rag_saves_verified_citations(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Streams SSE tokens, verifies inline citations against DB files, and saves turns."""
    snapshot = ClonedRepoSnapshot(
        branch="main",
        commit_sha="1" * 40,
        files=[
            RepoFileData(
                path="auth.py",
                language="python",
                loc=4,
                content=(
                    "def verify_password(plain, hashed):\n"
                    "    return plain == hashed\n"
                    "\n"
                    "# end\n"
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
        lambda texts, task_type="RETRIEVAL_DOCUMENT": [_basis_vector(0) for _ in texts],
    )
    monkeypatch.setattr(
        "app.services.search_service.embed_query",
        lambda _q: _basis_vector(0),
    )
    monkeypatch.setattr(
        "app.api.chat.stream_rag_answer",
        lambda _sys, _usr: iter([
            "Password verification happens in [auth.py:1-2]. ",
            "Ignore [hallucinated.py:1-9].",
        ]),
    )

    headers = _register_and_login(client, "chatter@example.com")
    repo_id = client.post(
        "/api/repositories",
        json={"github_url": "https://github.com/example/chat_demo"},
        headers=headers,
    ).json()["id"]

    # Cannot create conversation before analyzing repo
    assert (
        client.post(
            f"/api/repositories/{repo_id}/conversations",
            headers=headers,
        ).status_code
        == 400
    )

    assert client.post(f"/api/repositories/{repo_id}/analyze", headers=headers).status_code == 202

    conv_res = client.post(
        f"/api/repositories/{repo_id}/conversations",
        headers=headers,
    )
    assert conv_res.status_code == 201
    conv_id = conv_res.json()["id"]

    msg_res = client.post(
        f"/api/conversations/{conv_id}/messages",
        json={"content": "How does verify_password work?"},
        headers=headers,
    )
    assert msg_res.status_code == 200
    assert "text/event-stream" in msg_res.headers["content-type"]

    events = _parse_sse_events(msg_res.text)
    event_names = [name for name, _ in events]
    assert event_names == ["sources", "token", "token", "done"]

    done_payload = events[-1][1]
    assert isinstance(done_payload, dict)
    assert len(done_payload["citations"]) == 1
    assert done_payload["citations"][0]["file_path"] == "auth.py"
    assert done_payload["citations"][0]["start_line"] == 1
    assert done_payload["citations"][0]["end_line"] == 2

    # Verify history and auto-updated title persisted in PostgreSQL
    convs = client.get(
        f"/api/repositories/{repo_id}/conversations",
        headers=headers,
    ).json()
    assert convs[0]["title"] == "How does verify_password work?"

    messages = client.get(
        f"/api/conversations/{conv_id}/messages",
        headers=headers,
    ).json()
    assert [m["role"] for m in messages] == ["user", "assistant"]
    assert messages[1]["citations_json"][0]["file_path"] == "auth.py"


def test_chat_enforces_cross_user_isolation(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Another user cannot view, post to, or delete someone else's conversation."""
    monkeypatch.setattr(
        "app.services.ingestion_service.clone_and_scan_repository",
        lambda _url: ClonedRepoSnapshot("main", "2" * 40, [RepoFileData("a.py", "python", 1, "def a(): pass")]),
    )
    monkeypatch.setattr(
        "app.services.ingestion_service.embed_texts",
        lambda texts, task_type="RETRIEVAL_DOCUMENT": [_basis_vector(0) for _ in texts],
    )

    alice = _register_and_login(client, "alice_chat@example.com")
    bob = _register_and_login(client, "bob_chat@example.com")

    repo_id = client.post(
        "/api/repositories",
        json={"github_url": "https://github.com/example/chat_iso"},
        headers=alice,
    ).json()["id"]
    client.post(f"/api/repositories/{repo_id}/analyze", headers=alice)

    conv_id = client.post(
        f"/api/repositories/{repo_id}/conversations",
        headers=alice,
    ).json()["id"]

    assert client.get(f"/api/repositories/{repo_id}/conversations", headers=bob).status_code == 404
    assert client.get(f"/api/conversations/{conv_id}/messages", headers=bob).status_code == 404
    assert (
        client.post(
            f"/api/conversations/{conv_id}/messages",
            json={"content": "hello"},
            headers=bob,
        ).status_code
        == 404
    )
    assert client.delete(f"/api/conversations/{conv_id}", headers=bob).status_code == 404
