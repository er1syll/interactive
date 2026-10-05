"""Password hashing (argon2), JWT access tokens and refresh tokens."""

from __future__ import annotations

import threading
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from functools import cache

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from .config import Settings, get_settings

JWT_ALGORITHM = "HS256"

_hasher = PasswordHasher()

MAX_CONCURRENT_HASHES = 4
"""Each argon2 hash or check takes 64 MiB for a moment. Without a cap, a burst of
logins (a whole class at the start of a lab) multiplies that: 20 at once took the
API process to ~1 GB in the load check. Extra callers wait in their worker thread."""
_hash_slots = threading.BoundedSemaphore(MAX_CONCURRENT_HASHES)


class Role(StrEnum):
    STUDENT = "student"
    TEACHER = "teacher"
    ADMIN = "admin"


class TokenError(Exception):
    """The token is missing, malformed, expired or has a bad signature."""


@dataclass(frozen=True)
class TokenClaims:
    user_id: uuid.UUID
    role: Role


def hash_password(password: str) -> str:
    with _hash_slots:
        return _hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        with _hash_slots:
            return _hasher.verify(password_hash, password)
    except (VerificationError, InvalidHashError):
        return False


@cache
def _dummy_hash() -> str:
    return _hasher.hash("timing-equalizer")


def verify_password_dummy(password: str) -> None:
    """Spend the same time as a real check, so unknown emails can't be told apart by timing."""
    verify_password(_dummy_hash(), password)


def create_access_token(
    user_id: uuid.UUID, role: Role, *, settings: Settings | None = None, now: datetime | None = None
) -> str:
    settings = settings or get_settings()
    issued = now or datetime.now(UTC)
    payload = {
        "sub": str(user_id),
        "role": role.value,
        "type": "access",
        "iat": issued,
        "exp": issued + timedelta(minutes=settings.jwt_access_minutes),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=JWT_ALGORITHM)


def decode_access_token(token: str, *, settings: Settings | None = None) -> TokenClaims:
    settings = settings or get_settings()
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret,
            algorithms=[JWT_ALGORITHM],
            options={"require": ["sub", "role", "exp", "type"]},
        )
        if payload["type"] != "access":
            raise TokenError("not an access token")
        return TokenClaims(user_id=uuid.UUID(payload["sub"]), role=Role(payload["role"]))
    except (jwt.PyJWTError, ValueError) as exc:
        raise TokenError(str(exc)) from exc


def create_refresh_token(
    user_id: uuid.UUID, *, settings: Settings | None = None, now: datetime | None = None
) -> str:
    settings = settings or get_settings()
    issued = now or datetime.now(UTC)
    payload = {
        "sub": str(user_id),
        "type": "refresh",
        "jti": uuid.uuid4().hex,
        "iat": issued,
        "exp": issued + timedelta(days=settings.jwt_refresh_days),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=JWT_ALGORITHM)


def decode_refresh_token(token: str, *, settings: Settings | None = None) -> uuid.UUID:
    """User id from a valid refresh token."""
    settings = settings or get_settings()
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret,
            algorithms=[JWT_ALGORITHM],
            options={"require": ["sub", "exp", "type"]},
        )
        if payload["type"] != "refresh":
            raise TokenError("not a refresh token")
        return uuid.UUID(payload["sub"])
    except (jwt.PyJWTError, ValueError) as exc:
        raise TokenError(str(exc)) from exc
