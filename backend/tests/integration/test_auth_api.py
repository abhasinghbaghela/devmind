from fastapi.testclient import TestClient


def test_register_creates_user_and_hides_password_hash(client: TestClient) -> None:
    """Registering a user normalizes email, returns 201, and never leaks password_hash."""
    response = client.post(
        "/api/auth/register",
        json={"email": "NewUser@Example.COM", "password": "password123"},
    )

    assert response.status_code == 201
    data = response.json()
    assert data["email"] == "newuser@example.com"
    assert "id" in data
    assert "password_hash" not in data


def test_register_duplicate_email_returns_409(client: TestClient) -> None:
    """Registering the same email twice must fail with 409 Conflict."""
    payload = {"email": "dup@example.com", "password": "password123"}
    first = client.post("/api/auth/register", json=payload)
    second = client.post("/api/auth/register", json=payload)

    assert first.status_code == 201
    assert second.status_code == 409


def test_login_and_me_round_trip(client: TestClient) -> None:
    """User can register, log in for a JWT, and fetch /api/auth/me."""
    client.post(
        "/api/auth/register",
        json={"email": "alice@example.com", "password": "password123"},
    )

    login_response = client.post(
        "/api/auth/login",
        json={"email": "alice@example.com", "password": "password123"},
    )
    assert login_response.status_code == 200
    token = login_response.json()["access_token"]

    me_response = client.get(
        "/api/auth/me",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert me_response.status_code == 200
    assert me_response.json()["email"] == "alice@example.com"


def test_login_wrong_password_returns_401(client: TestClient) -> None:
    """Wrong password must return 401 Unauthorized."""
    client.post(
        "/api/auth/register",
        json={"email": "bob@example.com", "password": "password123"},
    )

    response = client.post(
        "/api/auth/login",
        json={"email": "bob@example.com", "password": "wrong-password"},
    )
    assert response.status_code == 401


def test_me_without_token_returns_401(client: TestClient) -> None:
    """Protected route must reject unauthenticated requests with 401."""
    response = client.get("/api/auth/me")
    assert response.status_code == 401
