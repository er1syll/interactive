"""GET /api/health: is the API up, can it reach the database, are the extensions there."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Response, status
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from twinlab_engine import MODELS

from . import __version__
from .core.db import SessionLocal


class ExtensionsOut(BaseModel):
    timescaledb: str | None
    vector: str | None


class HealthOut(BaseModel):
    status: Literal["ok", "degraded"]
    version: str
    db: Literal["ok", "error"]
    extensions: ExtensionsOut
    twin_models: list[str]


router = APIRouter(prefix="/api", tags=["system"])


@router.get(
    "/health",
    response_model=HealthOut,
    responses={503: {"model": HealthOut, "description": "Database unreachable"}},
)
async def health(response: Response) -> HealthOut:
    versions: dict[str, str] = {}
    try:
        async with SessionLocal() as session:
            rows = await session.execute(
                text(
                    "SELECT extname, extversion FROM pg_extension "
                    "WHERE extname IN ('timescaledb', 'vector')"
                )
            )
            versions = {name: version for name, version in rows}
        db_status: Literal["ok", "error"] = "ok"
    except (SQLAlchemyError, OSError):
        db_status = "error"
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE

    return HealthOut(
        status="ok" if db_status == "ok" else "degraded",
        version=__version__,
        db=db_status,
        extensions=ExtensionsOut(
            timescaledb=versions.get("timescaledb"), vector=versions.get("vector")
        ),
        twin_models=sorted(MODELS),
    )
