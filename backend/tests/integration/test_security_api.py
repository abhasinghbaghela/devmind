from fastapi.testclient import TestClient


def test_security_headers_attached_to_responses(client: TestClient) -> None:
    """Verifies baseline HTTP security headers and API CSP are present on responses."""
    res = client.get("/api/health")
    assert res.status_code == 200
    assert res.headers["x-content-type-options"] == "nosniff"
    assert res.headers["x-frame-options"] == "DENY"
    assert res.headers["referrer-policy"] == "strict-origin-when-cross-origin"
    assert "camera=()" in res.headers["permissions-policy"]
    assert res.headers["content-security-policy"] == (
        "default-src 'none'; frame-ancestors 'none'; base-uri 'none'"
    )


def test_auth_login_enforces_429_rate_limit_with_retry_after(
    client: TestClient,
) -> None:
    """Blocks repeated /api/auth/login attempts with 429 and Retry-After header."""
    for _ in range(15):
        res = client.post(
            "/api/auth/login",
            json={"email": "nobody@example.com", "password": "wrongpassword"},
        )
        assert res.status_code == 401

    blocked = client.post(
        "/api/auth/login",
        json={"email": "nobody@example.com", "password": "wrongpassword"},
    )
    assert blocked.status_code == 429
    assert int(blocked.headers["retry-after"]) >= 1
    assert "Rate limit exceeded" in blocked.json()["detail"]
