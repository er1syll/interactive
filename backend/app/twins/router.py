"""Recorded runs: telemetry as JSON (downsampled for charts) or as a full CSV."""

from __future__ import annotations

import csv
import io
import math
import uuid
from collections import defaultdict
from typing import Annotated

from fastapi import APIRouter, Query, Response
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import CurrentUser, SessionDep
from app.labs.access import get_session_for, not_found
from app.models import Telemetry, TwinRun, User
from app.models.enums import Role, TelemetrySource

router = APIRouter(prefix="/api/runs", tags=["runs"])


class SignalSeries(BaseModel):
    t: list[float]
    """Seconds since the run started."""
    v: list[float]


class TelemetryOut(BaseModel):
    run_id: uuid.UUID
    source: TelemetrySource
    signals: dict[str, SignalSeries]
    downsampled: bool


async def _get_run_for(session: AsyncSession, user: User, run_id: uuid.UUID) -> TwinRun:
    run = await session.get(TwinRun, run_id)
    if run is None:
        raise not_found("Run not found")
    if run.session_id is not None:
        await get_session_for(session, user, run.session_id)  # raises 404 if not allowed
    elif user.role not in (Role.TEACHER, Role.ADMIN):  # sandbox runs
        raise not_found("Run not found")
    return run


async def _rows(
    session: AsyncSession, run: TwinRun, source: TelemetrySource | None, signals: list[str]
) -> dict[tuple[str, TelemetrySource], tuple[list[float], list[float]]]:
    query = select(Telemetry).where(Telemetry.run_id == run.id)
    if source is not None:
        query = query.where(Telemetry.source == source)
    if signals:
        query = query.where(Telemetry.signal.in_(signals))
    series: dict[tuple[str, TelemetrySource], tuple[list[float], list[float]]] = defaultdict(
        lambda: ([], [])
    )
    for row in await session.scalars(query.order_by(Telemetry.signal, Telemetry.time)):
        t, v = series[(row.signal, row.source)]
        t.append((row.time - run.started_at).total_seconds())
        v.append(row.value)
    return series


@router.get("/{run_id}/telemetry", response_model=TelemetryOut)
async def telemetry(
    run_id: uuid.UUID,
    user: CurrentUser,
    session: SessionDep,
    signals: Annotated[str | None, Query(description="Comma-separated, e.g. theta,omega")] = None,
    source: TelemetrySource = TelemetrySource.SIM,
    max_points: Annotated[int, Query(ge=10, le=20000)] = 2000,
) -> TelemetryOut:
    """Series per signal, thinned to at most ``max_points`` by keeping every n-th sample."""
    run = await _get_run_for(session, user, run_id)
    wanted = [s.strip() for s in signals.split(",") if s.strip()] if signals else []
    out: dict[str, SignalSeries] = {}
    downsampled = False
    for (name, _), (t, v) in (await _rows(session, run, source, wanted)).items():
        stride = max(1, math.ceil(len(t) / max_points))
        downsampled = downsampled or stride > 1
        out[name] = SignalSeries(t=t[::stride], v=v[::stride])
    return TelemetryOut(run_id=run.id, source=source, signals=out, downsampled=downsampled)


@router.get(
    "/{run_id}/telemetry.csv",
    response_class=Response,
    responses={200: {"content": {"text/csv": {}}, "description": "All samples, one row per time"}},
)
async def telemetry_csv(run_id: uuid.UUID, user: CurrentUser, session: SessionDep) -> Response:
    """Every sample: a ``t_s`` column, then one column per signal (``_device`` for bench data)."""
    run = await _get_run_for(session, user, run_id)
    series = await _rows(session, run, None, [])
    columns = sorted(
        series,
        key=lambda key: (key[1] != TelemetrySource.SIM, key[0]),
    )
    table: dict[float, dict[int, float]] = defaultdict(dict)
    for index, key in enumerate(columns):
        for t, v in zip(*series[key], strict=True):
            table[round(t, 6)][index] = v

    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(
        ["t_s"]
        + [
            name if source is TelemetrySource.SIM else f"{name}_{source.value}"
            for name, source in columns
        ]
    )
    for t in sorted(table):
        row = table[t]
        writer.writerow(
            [f"{t:g}"] + [repr(row[i]) if i in row else "" for i in range(len(columns))]
        )
    return Response(
        buffer.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="run-{run.id}.csv"'},
    )
