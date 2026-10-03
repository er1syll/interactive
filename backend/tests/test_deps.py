import uuid

import httpx
import pytest
from fastapi import Depends, FastAPI

from app.core.deps import CurrentUser, current_user, require_role
from app.core.security import Role, create_access_token


def make_app() -> FastAPI:
    app = FastAPI()

    @app.get("/me")
    async def me(user: CurrentUser = Depends(current_user)) -> dict[str, str]:
        return {"role": user.role.value}

    @app.get("/teachers-only")
    async def teachers_only(
        user: CurrentUser = Depends(require_role(Role.TEACHER, Role.ADMIN)),
    ) -> dict[str, str]:
        return {"ok": "yes"}

    return app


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


async def test_valid_token_gives_current_user():
    token = create_access_token(uuid.uuid4(), Role.STUDENT)
    response = await get("/me", token)
    assert response.status_code == 200
    assert response.json() == {"role": "student"}


@pytest.mark.parametrize(
    ("role", "expected"), [(Role.STUDENT, 403), (Role.TEACHER, 200), (Role.ADMIN, 200)]
)
async def test_require_role(role, expected):
    token = create_access_token(uuid.uuid4(), role)
    assert (await get("/teachers-only", token)).status_code == expected
