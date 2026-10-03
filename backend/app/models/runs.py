"""Twin runs, their telemetry (TimescaleDB hypertable) and control events."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import BigInteger, Double, ForeignKey, Identity, Index, String, text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base

from .columns import CreatedAt, UUIDPk
from .enums import ActorType, ControlKind, RunStatus, TelemetrySource, pg_enum


class TwinRun(Base):
    __tablename__ = "twin_runs"

    id: Mapped[UUIDPk]
    session_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("lab_sessions.id", ondelete="CASCADE"), index=True
    )
    """None for teacher/sandbox runs."""
    twin_model_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("twin_models.id", ondelete="RESTRICT")
    )
    params: Mapped[dict[str, Any]]
    initial_state: Mapped[dict[str, Any] | None]
    faults: Mapped[dict[str, Any] | None]
    speed: Mapped[float] = mapped_column(server_default=text("1"))
    status: Mapped[RunStatus] = mapped_column(
        pg_enum(RunStatus, "run_status"), server_default=RunStatus.RUNNING.value
    )
    metrics: Mapped[dict[str, Any] | None]
    started_at: Mapped[CreatedAt]
    ended_at: Mapped[datetime | None]


class Telemetry(Base):
    """One sample of one signal. A TimescaleDB hypertable partitioned by ``time``.

    The primary key starts with run_id, so reading one run's signals is an index scan.
    """

    __tablename__ = "telemetry"

    run_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("twin_runs.id", ondelete="CASCADE"), primary_key=True
    )
    signal: Mapped[str] = mapped_column(String(32), primary_key=True)
    source: Mapped[TelemetrySource] = mapped_column(
        pg_enum(TelemetrySource, "telemetry_source"), primary_key=True
    )
    time: Mapped[datetime] = mapped_column(primary_key=True)
    value: Mapped[float] = mapped_column(Double)


class ControlEvent(Base):
    __tablename__ = "control_events"
    __table_args__ = (Index("ix_control_events_run_id_created_at", "run_id", "created_at"),)

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    run_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("twin_runs.id", ondelete="CASCADE"))
    actor_type: Mapped[ActorType] = mapped_column(pg_enum(ActorType, "actor_type"))
    actor_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    kind: Mapped[ControlKind] = mapped_column(pg_enum(ControlKind, "control_kind"))
    payload: Mapped[dict[str, Any]] = mapped_column(server_default=text("'{}'::jsonb"))
    sim_time: Mapped[float | None]
    created_at: Mapped[CreatedAt]
