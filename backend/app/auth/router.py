"""Login, token refresh and logout.

The access token (JWT, short-lived) is returned in the body and kept in memory by
the frontend. The refresh token lives in an httpOnly, SameSite=Strict cookie
scoped to /api/auth, so page scripts can't read it and other sites can't send it.
MVP shortcut (docs/10_mvp_plan.md §2): refresh tokens are not rotated or revoked
server-side yet; logout clears the cookie.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Cookie, HTTPException, Request, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from app.core.config import Settings, get_settings
from app.core.deps import SessionDep
from app.core.ratelimit import SlidingWindowLimiter
from app.core.security import (
    TokenError,
    create_access_token,
    create_refresh_token,
    decode_refresh_token,
    verify_password,
    verify_password_dummy,
)
from app.models import User
from app.users.router import build_me
from app.users.schemas import MeOut

router = APIRouter(prefix="/api/auth", tags=["auth"])

REFRESH_COOKIE = "twinlab_refresh"
COOKIE_PATH = "/api/auth"

login_limiter = SlidingWindowLimiter(limit=get_settings().login_failures_per_minute, window_s=60)


class LoginIn(BaseModel):
    email: str = Field(max_length=320)
    password: str = Field(max_length=200)


class TokenOut(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int
    """Seconds until the access token expires."""
    user: MeOut


def _bad_credentials() -> HTTPException:
    return HTTPException(status.HTTP_401_UNAUTHORIZED, "Wrong email or password")


def _set_refresh_cookie(response: Response, user: User, settings: Settings) -> None:
    response.set_cookie(
        REFRESH_COOKIE,
        create_refresh_token(user.id),
        max_age=settings.jwt_refresh_days * 24 * 3600,
        path=COOKIE_PATH,
        httponly=True,
        secure=settings.app_env == "production",
        samesite="strict",
    )


async def _token_out(session: AsyncSession, user: User, settings: Settings) -> TokenOut:
    return TokenOut(
        access_token=create_access_token(user.id, user.role),
        expires_in=settings.jwt_access_minutes * 60,
        user=await build_me(session, user),
    )


@router.post(
    "/login",
    response_model=TokenOut,
    responses={
        401: {"description": "Wrong email or password"},
        429: {"description": "Too many failed attempts"},
    },
)
async def login(
    body: LoginIn, request: Request, response: Response, session: SessionDep
) -> TokenOut:
    settings = get_settings()
    email = body.email.strip().lower()
    key = f"{email}|{request.client.host if request.client else '-'}"
    if login_limiter.blocked(key):
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "Too many failed attempts. Try again in a minute.",
            headers={"Retry-After": str(login_limiter.retry_after(key))},
        )

    user = await session.scalar(select(User).where(User.email == email))
    # argon2 is CPU-heavy: keep it off the event loop.
    if user is None:
        await run_in_threadpool(verify_password_dummy, body.password)
        ok = False
    else:
        ok = user.is_active and await run_in_threadpool(
            verify_password, user.password_hash, body.password
        )
    if user is None or not ok:
        login_limiter.hit(key)
        raise _bad_credentials()

    login_limiter.reset(key)
    user.last_login_at = datetime.now(UTC)
    await session.commit()
    _set_refresh_cookie(response, user, settings)
    return await _token_out(session, user, settings)


@router.post(
    "/refresh", response_model=TokenOut, responses={401: {"description": "No valid session"}}
)
async def refresh(
    session: SessionDep,
    refresh_token: Annotated[str | None, Cookie(alias=REFRESH_COOKIE)] = None,
) -> TokenOut:
    if refresh_token is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not signed in")
    try:
        user_id = decode_refresh_token(refresh_token)
    except TokenError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Session expired") from None
    user = await session.get(User, user_id)
    if user is None or not user.is_active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Account not found or disabled")
    return await _token_out(session, user, get_settings())


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(response: Response) -> None:
    settings = get_settings()
    response.delete_cookie(
        REFRESH_COOKIE,
        path=COOKIE_PATH,
        httponly=True,
        secure=settings.app_env == "production",
        samesite="strict",
    )
