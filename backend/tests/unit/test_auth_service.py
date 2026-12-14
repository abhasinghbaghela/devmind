import uuid

import pytest

from app.services.auth_service import (
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)


def test_hash_password_uses_unique_salt_and_verifies() -> None:
    """Hashing the same password twice must produce different salted hashes."""
    hash_one = hash_password("StrongPass123!")
    hash_two = hash_password("StrongPass123!")

    assert hash_one != "StrongPass123!"
    assert hash_one != hash_two
    assert verify_password("StrongPass123!", hash_one) is True
    assert verify_password("WrongPass!", hash_one) is False


def test_access_token_round_trip(monkeypatch: pytest.MonkeyPatch) -> None:
    """A valid JWT should decode back to the exact user UUID."""
    monkeypatch.setenv("JWT_SECRET_KEY", "unit-test-secret-key-at-least-32-bytes")
    user_id = uuid.uuid4()

    token = create_access_token(user_id)
    decoded_id = decode_access_token(token)

    assert decoded_id == user_id


def test_decode_rejects_tampered_token(monkeypatch: pytest.MonkeyPatch) -> None:
    """Modifying any part of a signed JWT must invalidate its signature."""
    monkeypatch.setenv("JWT_SECRET_KEY", "unit-test-secret-key-at-least-32-bytes")
    token = create_access_token(uuid.uuid4())
    tampered_token = token[:-4] + "abcd"

    with pytest.raises(ValueError, match="Invalid or expired"):
        decode_access_token(tampered_token)


def test_decode_rejects_expired_token(monkeypatch: pytest.MonkeyPatch) -> None:
    """Expired tokens must always be rejected."""
    monkeypatch.setenv("JWT_SECRET_KEY", "unit-test-secret-key-at-least-32-bytes")
    expired_token = create_access_token(uuid.uuid4(), expires_minutes=-1)

    with pytest.raises(ValueError, match="Invalid or expired"):
        decode_access_token(expired_token)
