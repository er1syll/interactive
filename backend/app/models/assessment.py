"""Submissions and per-task answers."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import ForeignKey, Index, Text, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base

from .columns import CreatedAt, UUIDPk
from .enums import SubmissionStatus, pg_enum


class Submission(Base):
    __tablename__ = "submissions"
    __table_args__ = (Index("ix_submissions_assignment_id_status", "assignment_id", "status"),)

    id: Mapped[UUIDPk]
    session_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("lab_sessions.id", ondelete="CASCADE"), unique=True
    )
    student_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    assignment_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("assignments.id", ondelete="CASCADE")
    )
    conclusion_md: Mapped[str | None] = mapped_column(Text)
    auto_score: Mapped[float | None]
    ai_score: Mapped[float | None]
    final_score: Mapped[float | None]
    ai_feedback: Mapped[dict[str, Any] | None]
    teacher_comment: Mapped[str | None] = mapped_column(Text)
    is_late: Mapped[bool] = mapped_column(server_default=text("false"))
    status: Mapped[SubmissionStatus] = mapped_column(
        pg_enum(SubmissionStatus, "submission_status"),
        server_default=SubmissionStatus.AUTO_GRADED.value,
    )
    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    submitted_at: Mapped[CreatedAt]
    reviewed_at: Mapped[datetime | None]


class SubmissionAnswer(Base):
    __tablename__ = "submission_answers"
    __table_args__ = (UniqueConstraint("submission_id", "task_id"),)

    id: Mapped[UUIDPk]
    submission_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("submissions.id", ondelete="CASCADE")
    )
    task_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("lab_tasks.id", ondelete="CASCADE"))
    answer: Mapped[Any] = mapped_column(JSONB)
    expected: Mapped[Any | None] = mapped_column(JSONB)
    is_correct: Mapped[bool | None]
    score: Mapped[float] = mapped_column(server_default=text("0"))
    feedback: Mapped[str | None] = mapped_column(Text)
