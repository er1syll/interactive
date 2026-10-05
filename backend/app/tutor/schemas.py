from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.models import TutorMessage
from app.models.enums import TutorMode, TutorRole

MAX_QUESTION = 2000


class OpenConversationIn(BaseModel):
    session_id: uuid.UUID


class AskIn(BaseModel):
    content: str = Field(min_length=1, max_length=MAX_QUESTION)


class RatingIn(BaseModel):
    rating: Literal[-1, 1] | None
    """Thumbs down / up, or null to clear."""


class ProposalOut(BaseModel):
    changes: dict[str, float]
    reason: str
    live: list[str]
    """Applied at once to a running experiment."""
    needs_reset: list[str]
    """Applied with Reset (or the next Start)."""


class CitationOut(BaseModel):
    n: int
    """The [n] marker in the answer."""
    document_id: uuid.UUID
    title: str
    page: int | None
    heading: str | None


class TutorMessageOut(BaseModel):
    id: int
    role: TutorRole
    content: str
    proposals: list[ProposalOut]
    citations: list[CitationOut]
    """Course materials the answer cites."""
    flagged: bool
    """The answer-leak guard hid a number in this answer."""
    rating: int | None
    created_at: datetime

    @classmethod
    def of(cls, message: TutorMessage) -> TutorMessageOut:
        calls: list[dict[str, Any]] = (message.tool_calls or {}).get("calls", [])
        return cls(
            id=message.id,
            role=message.role,
            content=message.content,
            proposals=[
                ProposalOut.model_validate(call["result"]["proposal"])
                for call in calls
                if call.get("name") == "propose_parameters" and call.get("result", {}).get("ok")
            ],
            citations=[
                CitationOut.model_validate(c) for c in (message.citations or {}).get("cited", [])
            ],
            flagged=message.flagged,
            rating=message.rating,
            created_at=message.created_at,
        )


class ConversationOut(BaseModel):
    id: uuid.UUID
    session_id: uuid.UUID | None
    tutor_mode: TutorMode
    provider: str
    """"openai", or "fake" (demo answers when no API key is configured)."""
    guard_active: bool
    """Hints mode before the due date: numbers matching an answer are hidden."""
    materials: int
    """Ready course materials the tutor searches."""
    messages: list[TutorMessageOut]
