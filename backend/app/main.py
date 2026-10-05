"""FastAPI application entry point: ``uvicorn app.main:app``."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime

from fastapi import FastAPI
from sqlalchemy import select, update
from sqlalchemy.exc import SQLAlchemyError

from . import __version__, health
from .assessment.router import router as assessment_router
from .assessment.submissions import router as submissions_router
from .auth.router import router as auth_router
from .core.config import get_settings
from .core.db import SessionLocal, engine
from .core.jobs import BackgroundJobs
from .labs.router import router as assignments_router
from .llm import build_llm
from .llm.embeddings import build_embedder
from .models import Document, TwinRun
from .models.enums import DocumentStatus, RunStatus
from .rag.ingest import process_document
from .rag.router import router as materials_router
from .sessions.router import router as sessions_router
from .sessions.ws import router as sessions_ws_router
from .tutor.router import router as tutor_router
from .twins.engine_client import InProcessEngine
from .twins.live import LiveRegistry
from .twins.router import router as runs_router
from .users.router import router as users_router

log = logging.getLogger("twinlab")


async def mark_interrupted_runs() -> None:
    """Runs left 'running' by a previous process (crash, restart) can't continue."""
    try:
        async with SessionLocal() as db:
            result = await db.execute(
                update(TwinRun)
                .where(TwinRun.status.in_([RunStatus.RUNNING, RunStatus.PAUSED]))
                .values(status=RunStatus.FAILED, ended_at=datetime.now(UTC))
            )
            await db.commit()
        if result.rowcount:  # type: ignore[attr-defined]
            log.warning("marked %d interrupted run(s) as failed", result.rowcount)  # type: ignore[attr-defined]
    except (SQLAlchemyError, OSError):
        log.warning("database unavailable at startup; skipped marking interrupted runs")


async def resume_unfinished_documents(app: FastAPI) -> None:
    """Uploads that a restart interrupted are processed again."""
    try:
        async with SessionLocal() as db:
            ids = list(
                await db.scalars(
                    select(Document.id).where(
                        Document.status.in_([DocumentStatus.UPLOADED, DocumentStatus.PROCESSING])
                    )
                )
            )
    except (SQLAlchemyError, OSError):
        return
    storage = get_settings().storage_dir
    for document_id in ids:
        app.state.jobs.spawn(
            process_document(document_id, app.state.embedder, storage),
            name=f"ingest-{document_id}",
        )


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    await mark_interrupted_runs()
    await resume_unfinished_documents(app)
    yield
    await app.state.live.shutdown()
    try:
        async with asyncio.timeout(10):
            await app.state.jobs.wait()
    except TimeoutError:
        log.warning("shutting down with document processing still running")
    await engine.dispose()


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="TwinLab API",
        version=__version__,
        docs_url="/api/docs",
        redoc_url=None,
        openapi_url="/api/openapi.json",
        lifespan=lifespan,
    )
    app.state.live = LiveRegistry(
        InProcessEngine(
            frame_rate=settings.engine_frame_rate,
            time_scale=settings.engine_time_scale,
            max_sim_time=settings.engine_max_run_s,
        ),
        settings,
    )
    app.state.llm = build_llm(settings)
    app.state.embedder = build_embedder(settings)
    app.state.jobs = BackgroundJobs()
    for router in (
        health.router,
        auth_router,
        users_router,
        assignments_router,
        assessment_router,
        submissions_router,
        sessions_router,
        sessions_ws_router,
        runs_router,
        tutor_router,
        materials_router,
    ):
        app.include_router(router)
    return app


app = create_app()
