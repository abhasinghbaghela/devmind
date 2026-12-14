from fastapi.testclient import TestClient


def _register_and_get_headers(client: TestClient, email: str) -> dict[str, str]:
    """Helper to register a user, log in, and return Authorization headers."""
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


def test_create_and_list_repositories(client: TestClient) -> None:
    """User can register a normalized GitHub URL and list it back."""
    headers = _register_and_get_headers(client, "alice@example.com")

    create_res = client.post(
        "/api/repositories",
        json={"github_url": "https://github.com/pallets/flask.git"},
        headers=headers,
    )
    assert create_res.status_code == 201
    created = create_res.json()
    assert created["name"] == "pallets/flask"
    assert created["github_url"] == "https://github.com/pallets/flask"
    assert created["status"] == "pending"

    list_res = client.get("/api/repositories", headers=headers)
    assert list_res.status_code == 200
    assert len(list_res.json()) == 1
    assert list_res.json()[0]["id"] == created["id"]


def test_duplicate_repository_returns_409(client: TestClient) -> None:
    """Normalized URLs prevent the same user from registering duplicates."""
    headers = _register_and_get_headers(client, "dup@example.com")

    first = client.post(
        "/api/repositories",
        json={"github_url": "https://github.com/pallets/flask"},
        headers=headers,
    )
    second = client.post(
        "/api/repositories",
        json={"github_url": "https://github.com/pallets/flask/"},
        headers=headers,
    )

    assert first.status_code == 201
    assert second.status_code == 409


def test_cross_user_isolation_and_delete(client: TestClient) -> None:
    """Users cannot read or delete repositories owned by another user."""
    alice_headers = _register_and_get_headers(client, "alice2@example.com")
    bob_headers = _register_and_get_headers(client, "bob2@example.com")

    create_res = client.post(
        "/api/repositories",
        json={"github_url": "https://github.com/fastapi/fastapi"},
        headers=alice_headers,
    )
    repo_id = create_res.json()["id"]

    # Bob can also register the same public repo for himself, and only sees his own
    bob_create = client.post(
        "/api/repositories",
        json={"github_url": "https://github.com/fastapi/fastapi"},
        headers=bob_headers,
    )
    assert bob_create.status_code == 201
    assert len(client.get("/api/repositories", headers=bob_headers).json()) == 1

    # Bob cannot fetch or delete Alice's repo
    assert client.get(f"/api/repositories/{repo_id}", headers=bob_headers).status_code == 404
    assert client.delete(f"/api/repositories/{repo_id}", headers=bob_headers).status_code == 404

    # Alice can fetch and delete her own repo
    assert client.get(f"/api/repositories/{repo_id}", headers=alice_headers).status_code == 200
    assert client.delete(f"/api/repositories/{repo_id}", headers=alice_headers).status_code == 204
    assert client.get(f"/api/repositories/{repo_id}", headers=alice_headers).status_code == 404


def test_rejects_unsafe_url_and_unauthenticated_requests(client: TestClient) -> None:
    """Reject non-HTTPS/non-GitHub URLs (422) and missing auth tokens (401)."""
    assert client.get("/api/repositories").status_code == 401

    headers = _register_and_get_headers(client, "sec@example.com")
    bad_res = client.post(
        "/api/repositories",
        json={"github_url": "file:///etc/passwd"},
        headers=headers,
    )
    assert bad_res.status_code == 422
