import httpx
import pytest
from conftest import ADMIN, STUDENT1, TEACHER
from fastapi import Depends, FastAPI
from sqlalchemy import select, update

from app.core.db import SessionLocal
from app.core.deps import CurrentUser, require_role
from app.core.security import Role, create_access_token
from app.models import User

pytestmark = pytest.mark.usefixtures("clean")


def make_app() -> FastAPI:
    app = FastAPI()

    @app.get("/me")
    async def me(user: CurrentUser) -> dict[str, str]:
        return {"email": user.email}

    @app.get("/teachers-only")
    async def teachers_only(
        user: User = Depends(require_role(Role.TEACHER, Role.ADMIN)),
    ) -> dict[str, str]:
        return {"ok": "yes"}

    return app


async def token_for(email: str) -> str:
    async with SessionLocal() as session:
        user = await session.scalar(select(User).where(User.email == email))
    return create_access_token(user.id, user.role)


async def get(path: str, token: str | None = None) -> httpx.Response:
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    transport = httpx.ASGITransport(app=make_app())
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.get(path, headers=headers)


async def test_missing_token_is_401():
    response = await get("/me")
    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


async def test_bad_token_is_401():
    assert (await get("/me", "garbage")).status_code == 401


async def test_valid_token_loads_the_user_from_the_database():
    response = await get("/me", await token_for(STUDENT1))
    assert response.status_code == 200
    assert response.json() == {"email": STUDENT1}


async def test_token_of_a_disabled_user_is_401():
    token = await token_for(STUDENT1)
    async with SessionLocal() as session:
        await session.execute(update(User).where(User.email == STUDENT1).values(is_active=False))
        await session.commit()
    assert (await get("/me", token)).status_code == 401


@pytest.mark.parametrize(("email", "expected"), [(STUDENT1, 403), (TEACHER, 200), (ADMIN, 200)])
async def test_require_role(email, expected):
    assert (await get("/teachers-only", await token_for(email))).status_code == expected


async def test_role_comes_from_the_database_not_the_token():
    async with SessionLocal() as session:
        student = await session.scalar(select(User).where(User.email == STUDENT1))
    forged_role = create_access_token(student.id, Role.TEACHER)  # signed, but claims teacher
    assert (await get("/teachers-only", forged_role)).status_code == 403
