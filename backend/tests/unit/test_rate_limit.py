import uuid
from types import SimpleNamespace

import pytest

from app.core.rate_limit import (
    SlidingWindowRateLimiter,
    extract_client_ip,
    extract_client_key,
)
from app.services.auth_service import create_access_token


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

    other_allowed, _ = limiter.check("auth:login", "ip:5.6.7.8", 2, 60)
    assert other_allowed is True

    now += 61.0
    recovered, retry4 = limiter.check("auth:login", "ip:1.2.3.4", 2, 60)
    assert (recovered, retry4) == (True, 0)


def test_extract_client_ip_ignores_untrusted_forwarded_header(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Ignores X-Forwarded-For from untrusted peers and extracts rightmost client behind proxy."""
    monkeypatch.setenv("TRUSTED_PROXY_IPS", "127.0.0.1,10.0.0.2")

    spoofed_direct = SimpleNamespace(
        headers={"x-forwarded-for": "9.9.9.9"},
        client=SimpleNamespace(host="198.51.100.7"),
    )
    assert extract_client_ip(spoofed_direct) == "198.51.100.7"

    via_trusted_proxy = SimpleNamespace(
        headers={"x-forwarded-for": "9.9.9.9, 203.0.113.5, 10.0.0.2"},
        client=SimpleNamespace(host="127.0.0.1"),
    )
    assert extract_client_ip(via_trusted_proxy) == "203.0.113.5"


def test_extract_client_key_binds_to_verified_user_id_preventing_token_rotation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Uses decoded user UUID so token rotation shares one quota and forged tokens fall back to IP."""
    monkeypatch.setenv("JWT_SECRET_KEY", "test-rate-limit-secret-key-at-least-32b")
    user_a = uuid.uuid4()
    user_b = uuid.uuid4()

    token_a1 = create_access_token(user_a, expires_minutes=15)
    token_a2 = create_access_token(user_a, expires_minutes=30)
    token_b = create_access_token(user_b, expires_minutes=15)

    req_a1 = SimpleNamespace(
        headers={"authorization": f"Bearer {token_a1}"},
        client=SimpleNamespace(host="198.51.100.1"),
    )
    req_a2 = SimpleNamespace(
        headers={"authorization": f"Bearer {token_a2}"},
        client=SimpleNamespace(host="198.51.100.2"),
    )
    req_b = SimpleNamespace(
        headers={"authorization": f"Bearer {token_b}"},
        client=SimpleNamespace(host="198.51.100.1"),
    )
    req_forged = SimpleNamespace(
        headers={"authorization": "Bearer forged-random-token"},
        client=SimpleNamespace(host="198.51.100.1"),
    )

    assert extract_client_key(req_a1, per_user=True) == f"user:{user_a}"
    assert extract_client_key(req_a2, per_user=True) == f"user:{user_a}"
    assert extract_client_key(req_b, per_user=True) == f"user:{user_b}"
    assert extract_client_key(req_forged, per_user=True) == "ip:198.51.100.1"
