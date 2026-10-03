"""Assignments of labs to groups, per-student variants and lab sessions."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import BigInteger, CheckConstraint, ForeignKey, Index, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base

from .columns import CreatedAt, UUIDPk
from .enums import SessionMode, SessionStatus, TutorMode, pg_enum


class Assignment(Base):
    __tablename__ = "assignments"
    __table_args__ = (
        CheckConstraint("due_at > opens_at", name="due_after_open"),
        Index("ix_assignments_group_id_due_at", "group_id", "due_at"),
    )

    id: Mapped[UUIDPk]
    lab_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("labs.id", ondelete="CASCADE"), index=True)
    group_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("groups.id", ondelete="CASCADE"))
    assigned_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    opens_at: Mapped[datetime]
    due_at: Mapped[datetime]
    tutor_mode: Mapped[TutorMode] = mapped_column(
        pg_enum(TutorMode, "tutor_mode"), server_default=TutorMode.HINTS.value
    )
    max_attempts: Mapped[int] = mapped_column(server_default=text("3"))
    created_at: Mapped[CreatedAt]


class LabVariant(Base):
    """Parameters one student gets for one assignment (MVP Step 4 generates them)."""

    __tablename__ = "lab_variants"
    __table_args__ = (UniqueConstraint("assignment_id", "student_id"),)

    id: Mapped[UUIDPk]
    assignment_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("assignments.id", ondelete="CASCADE")
    )
    student_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    params: Mapped[dict[str, Any]]
    seed: Mapped[int] = mapped_column(BigInteger)
    created_at: Mapped[CreatedAt]


class LabSession(Base):
    """One attempt of a student at an assignment."""

    __tablename__ = "lab_sessions"
    __table_args__ = (UniqueConstraint("assignment_id", "student_id", "attempt_no"),)

    id: Mapped[UUIDPk]
    assignment_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("assignments.id", ondelete="CASCADE")
    )
    student_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    variant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("lab_variants.id", ondelete="CASCADE"))
    mode: Mapped[SessionMode] = mapped_column(
        pg_enum(SessionMode, "session_mode"), server_default=SessionMode.SIMULATION.value
    )
    status: Mapped[SessionStatus] = mapped_column(
        pg_enum(SessionStatus, "session_status"), server_default=SessionStatus.ACTIVE.value
    )
    attempt_no: Mapped[int] = mapped_column(server_default=text("1"))
    active_seconds: Mapped[int] = mapped_column(server_default=text("0"))
    draft_answers: Mapped[dict[str, Any]] = mapped_column(server_default=text("'{}'::jsonb"))
    started_at: Mapped[CreatedAt]
    ended_at: Mapped[datetime | None]
