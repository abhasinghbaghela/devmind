from types import SimpleNamespace

from app.core.rate_limit import SlidingWindowRateLimiter, extract_client_key


def test_sliding_window_blocks_after_max_requests_and_recovers() -> None:
    """Enforces sliding-window quota and allows requests again once the window expires."""
    now = 100.0
    limiter = SlidingWindowRateLimiter(clock=lambda: now)

    allowed1, retry1 = limiter.check("auth:login", "ip:1.2.3.4", 2, 60)
    allowed2, retry2 = limiter.check("auth:login", "ip:1.2.3.4", 2, 60)
    allowed3, retry3 = limiter.check("auth:login", "ip:1.2.3.4", 2, 60)

    assert (allowed1, retry1) == (True, 0)
    assert (allowed2, retry2) == (True, 0)
    assert allowed3 is False
    assert retry3 == 60

    # Different client key has an independent quota
    other_allowed, _ = limiter.check("auth:login", "ip:5.6.7.8", 2, 60)
    assert other_allowed is True

    # Advance clock past the 60s window
    now += 61.0
    recovered, retry4 = limiter.check("auth:login", "ip:1.2.3.4", 2, 60)
    assert (recovered, retry4) == (True, 0)


def test_extract_client_key_isolates_users_behind_same_ip() -> None:
    """Uses hashed Bearer tokens for per_user scopes even behind a shared IP."""
    req_a = SimpleNamespace(
        headers={"x-forwarded-for": "10.0.0.1", "authorization": "Bearer token-a"},
        client=SimpleNamespace(host="127.0.0.1"),
    )
    req_b = SimpleNamespace(
        headers={"x-forwarded-for": "10.0.0.1", "authorization": "Bearer token-b"},
        client=SimpleNamespace(host="127.0.0.1"),
    )

    assert extract_client_key(req_a, per_user=False) == "ip:10.0.0.1"
    key_a = extract_client_key(req_a, per_user=True)
    key_b = extract_client_key(req_b, per_user=True)
    assert key_a.startswith("user:")
    assert key_a != key_b
