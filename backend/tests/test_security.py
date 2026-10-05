import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta

import pytest

from app.core import security
from app.core.config import Settings
from app.core.security import (
    MAX_CONCURRENT_HASHES,
    Role,
    TokenError,
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)


def test_password_hash_roundtrip():
    hashed = hash_password("s3cret-pass")
    assert hashed != "s3cret-pass"
    assert verify_password(hashed, "s3cret-pass")
    assert not verify_password(hashed, "wrong-pass")


def test_verify_password_rejects_garbage_hash():
    assert not verify_password("not-a-hash", "anything")


def test_password_checks_run_a_few_at_a_time(monkeypatch):
    running = peak = 0
    lock = threading.Lock()

    class SlowHasher:
        def verify(self, password_hash, password):
            nonlocal running, peak
            with lock:
                running += 1
                peak = max(peak, running)
            time.sleep(0.02)
            with lock:
                running -= 1
            return True

    monkeypatch.setattr(security, "_hasher", SlowHasher())
    with ThreadPoolExecutor(max_workers=20) as pool:
        results = list(pool.map(lambda _: verify_password("h", "p"), range(20)))

    assert all(results)
    assert peak == MAX_CONCURRENT_HASHES


def test_access_token_roundtrip():
    user_id = uuid.uuid4()
    claims = decode_access_token(create_access_token(user_id, Role.TEACHER))
    assert claims.user_id == user_id
    assert claims.role is Role.TEACHER


def test_expired_token_rejected():
    token = create_access_token(
        uuid.uuid4(), Role.STUDENT, now=datetime.now(UTC) - timedelta(hours=2)
    )
    with pytest.raises(TokenError):
        decode_access_token(token)


def test_token_signed_with_another_secret_rejected():
    other = Settings(jwt_secret="x" * 40)
    token = create_access_token(uuid.uuid4(), Role.STUDENT, settings=other)
    with pytest.raises(TokenError):
        decode_access_token(token)


def test_garbage_token_rejected():
    with pytest.raises(TokenError):
        decode_access_token("not.a.token")


def test_production_requires_real_jwt_secret():
    with pytest.raises(ValueError):
        Settings(app_env="production")
    with pytest.raises(ValueError):
        Settings(app_env="production", jwt_secret="too-short")
    assert Settings(app_env="production", jwt_secret="a" * 32).app_env == "production"
