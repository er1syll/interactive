"""AI tutor conversations and messages (docs/04_erd.md, docs/06_ai_modules.md §2.6)."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    ForeignKey,
    Identity,
    Index,
    SmallInteger,
    String,
    Text,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base

from .columns import CreatedAt, UUIDPk
from .enums import TutorRole, pg_enum


class TutorConversation(Base):
    """One chat thread. In the MVP: one per lab session, with its student."""

    __tablename__ = "tutor_conversations"

    id: Mapped[UUIDPk]
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    course_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("courses.id", ondelete="CASCADE"))
    session_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("lab_sessions.id", ondelete="CASCADE"), unique=True
    )
    created_at: Mapped[CreatedAt]


class TutorMessage(Base):
    __tablename__ = "tutor_messages"
    __table_args__ = (
        Index("ix_tutor_messages_conversation_id_id", "conversation_id", "id"),
        CheckConstraint("rating IN (-1, 1)", name="rating_is_vote"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    conversation_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tutor_conversations.id", ondelete="CASCADE")
    )
    role: Mapped[TutorRole] = mapped_column(pg_enum(TutorRole, "tutor_role"))
    content: Mapped[str] = mapped_column(Text)
    citations: Mapped[dict[str, Any] | None]
    tool_calls: Mapped[dict[str, Any] | None]
    """Assistant messages: ``{"calls": [{name, arguments, result}], "stop": ...}``."""
    twin_snapshot: Mapped[dict[str, Any] | None]
    """What the tutor saw of the twin when it answered."""
    model: Mapped[str | None] = mapped_column(String(100))
    input_tokens: Mapped[int | None]
    output_tokens: Mapped[int | None]
    cached_tokens: Mapped[int | None]
    flagged: Mapped[bool] = mapped_column(server_default=text("false"))
    """The answer-leak guard masked a number in this answer."""
    rating: Mapped[int | None] = mapped_column(SmallInteger)
    """The student's thumbs up (1) or down (-1)."""
    created_at: Mapped[CreatedAt]
