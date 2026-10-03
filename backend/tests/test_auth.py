import pytest
from conftest import DEMO_PASSWORD, STUDENT1, TEACHER, login
from sqlalchemy import select, update

from app.auth.router import REFRESH_COOKIE, login_limiter
from app.core.db import SessionLocal
from app.core.security import create_access_token
from app.models import User

pytestmark = pytest.mark.usefixtures("clean")


async def test_login_returns_token_user_and_refresh_cookie(client):
    response = await client.post(
        "/api/auth/login", json={"email": STUDENT1, "password": DEMO_PASSWORD}
    )

    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "bearer"
    assert body["expires_in"] == 60 * 60
    assert body["user"]["email"] == STUDENT1
    assert body["user"]["role"] == "student"
    assert [g["name"] for g in body["user"]["groups"]] == ["VT-22-1"]

    cookie = response.headers["set-cookie"]
    assert cookie.startswith(f"{REFRESH_COOKIE}=")
    assert "HttpOnly" in cookie
    assert "SameSite=strict" in cookie
    assert "Path=/api/auth" in cookie

    async with SessionLocal() as session:
        user = await session.scalar(select(User).where(User.email == STUDENT1))
        assert user.last_login_at is not None


async def test_email_is_case_and_space_insensitive(client):
    response = await client.post(
        "/api/auth/login", json={"email": "  Student1@Example.COM ", "password": DEMO_PASSWORD}
    )
    assert response.status_code == 200


@pytest.mark.parametrize(
    ("email", "password"),
    [(STUDENT1, "wrong-password"), ("nobody@example.com", DEMO_PASSWORD)],
)
async def test_bad_credentials_get_the_same_answer(client, email, password):
    response = await client.post("/api/auth/login", json={"email": email, "password": password})
    assert response.status_code == 401
    assert response.json()["detail"] == "Wrong email or password"


async def test_disabled_account_cannot_log_in_or_use_old_tokens(client):
    headers = await login(client, STUDENT1)
    async with SessionLocal() as session:
        await session.execute(update(User).where(User.email == STUDENT1).values(is_active=False))
        await session.commit()

    assert (await client.get("/api/me", headers=headers)).status_code == 401
    response = await client.post(
        "/api/auth/login", json={"email": STUDENT1, "password": DEMO_PASSWORD}
    )
    assert response.status_code == 401


async def test_me(client):
    headers = await login(client, TEACHER)
    response = await client.get("/api/me", headers=headers)
    assert response.status_code == 200
    assert response.json()["role"] == "teacher"
    assert response.json()["groups"] == []

    assert (await client.get("/api/me")).status_code == 401


async def test_refresh_with_cookie_gives_a_new_access_token(client):
    await login(client, STUDENT1)  # client keeps the refresh cookie

    response = await client.post("/api/auth/refresh")

    assert response.status_code == 200
    token = response.json()["access_token"]
    me = await client.get("/api/me", headers={"Authorization": f"Bearer {token}"})
    assert me.json()["email"] == STUDENT1


async def test_refresh_rejects_missing_or_wrong_tokens(client):
    assert (await client.post("/api/auth/refresh")).status_code == 401

    client.cookies.set(REFRESH_COOKIE, "garbage", path="/api/auth")
    assert (await client.post("/api/auth/refresh")).status_code == 401

    async with SessionLocal() as session:
        user = await session.scalar(select(User).where(User.email == STUDENT1))
    access_token = create_access_token(user.id, user.role)  # wrong token type
    client.cookies.set(REFRESH_COOKIE, access_token, path="/api/auth")
    assert (await client.post("/api/auth/refresh")).status_code == 401


async def test_logout_clears_the_cookie(client):
    await login(client, STUDENT1)

    response = await client.post("/api/auth/logout")

    assert response.status_code == 204
    assert 'twinlab_refresh=""' in response.headers["set-cookie"]
    assert "Max-Age=0" in response.headers["set-cookie"]
    assert (await client.post("/api/auth/refresh")).status_code == 401


async def test_repeated_failures_are_rate_limited_per_account(client, monkeypatch):
    monkeypatch.setattr(login_limiter, "limit", 3)
    wrong = {"email": STUDENT1, "password": "wrong-password"}
    for _ in range(3):
        assert (await client.post("/api/auth/login", json=wrong)).status_code == 401

    blocked = await client.post("/api/auth/login", json=wrong)
    assert blocked.status_code == 429
    assert int(blocked.headers["retry-after"]) >= 1
    # Even the right password waits until the window passes.
    right = {"email": STUDENT1, "password": DEMO_PASSWORD}
    assert (await client.post("/api/auth/login", json=right)).status_code == 429
    # Other accounts behind the same address are not affected (a classroom shares one IP).
    other = {"email": TEACHER, "password": DEMO_PASSWORD}
    assert (await client.post("/api/auth/login", json=other)).status_code == 200
