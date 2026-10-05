from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.models.enums import DocumentStatus, Locale

from .access import CourseRole


class CourseOut(BaseModel):
    id: uuid.UUID
    code: str
    title: str
    role: CourseRole
    """How the caller relates to the course: manages materials, or reads them."""
    documents: int
    """Materials the caller can see (students: ready ones only)."""


class DocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    course_id: uuid.UUID
    title: str
    filename: str
    mime: str
    size_bytes: int
    language: Locale | None
    status: DocumentStatus
    pages: int | None
    chunks: int | None
    error: str | None
    created_at: datetime
    needs_reindex: bool = False
    """Indexed with another embedding model than the current one: reprocess it."""
