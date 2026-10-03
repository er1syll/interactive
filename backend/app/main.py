"""FastAPI application entry point: ``uvicorn app.main:app``."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from . import __version__, health
from .assessment.router import router as assessment_router
from .auth.router import router as auth_router
from .core.db import engine
from .labs.router import router as assignments_router
from .sessions.router import router as sessions_router
from .twins.router import router as runs_router
from .users.router import router as users_router


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    yield
    await engine.dispose()


def create_app() -> FastAPI:
    app = FastAPI(
        title="TwinLab API",
        version=__version__,
        docs_url="/api/docs",
        redoc_url=None,
        openapi_url="/api/openapi.json",
        lifespan=lifespan,
    )
    for router in (
        health.router,
        auth_router,
        users_router,
        assignments_router,
        assessment_router,
        sessions_router,
        runs_router,
    ):
        app.include_router(router)
    return app


app = create_app()
