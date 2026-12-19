import os
import uuid
from datetime import datetime, timedelta, timezone

import jwt
from pwdlib import PasswordHash

from app.core.config import get_jwt_secret

JWT_ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = int(os.getenv("JWT_EXPIRE_MINUTES", "240"))

# Argon2 password hasher (modern recommended replacement for older bcrypt wrappers)
password_hasher = PasswordHash.recommended()


def hash_password(plain_password: str) -> str:
    """Hash a plain-text password with a random salt using Argon2."""
    return password_hasher.hash(plain_password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a plain-text password against a stored Argon2 hash."""
    return password_hasher.verify(plain_password, hashed_password)


def create_access_token(
    user_id: uuid.UUID,
    expires_minutes: int = ACCESS_TOKEN_EXPIRE_MINUTES,
) -> str:
    """Create a signed JWT containing the user's UUID ('sub') and expiry ('exp')."""
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user_id),
        "iat": now,
        "exp": now + timedelta(minutes=expires_minutes),
    }
    return jwt.encode(payload, get_jwt_secret(), algorithm=JWT_ALGORITHM)


def decode_access_token(token: str) -> uuid.UUID:
    """Verify a JWT's signature and expiration, returning the user's UUID."""
    try:
        payload = jwt.decode(
            token,
            get_jwt_secret(),
            algorithms=[JWT_ALGORITHM],
        )
        subject = payload.get("sub")
        if not subject:
            raise ValueError("Token missing subject claim")
        return uuid.UUID(subject)
    except (jwt.PyJWTError, ValueError) as exc:
        raise ValueError("Invalid or expired authentication token") from exc
