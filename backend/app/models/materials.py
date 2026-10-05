"""Course materials for the tutor's retrieval (docs/04_erd.md, docs/06_ai_modules.md §3)."""

from __future__ import annotations

import uuid

from pgvector.sqlalchemy import Vector
from sqlalchemy import BigInteger, Computed, ForeignKey, Identity, Index, String, Text
from sqlalchemy.dialects.postgresql import TSVECTOR
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base

from .columns import CreatedAt, UUIDPk
from .enums import DocumentStatus, Locale, pg_enum

EMBEDDING_DIMS = 1024


class Document(Base):
    __tablename__ = "documents"
    __table_args__ = (Index("ix_documents_course_id_status", "course_id", "status"),)

    id: Mapped[UUIDPk]
    course_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("courses.id", ondelete="CASCADE"))
    title: Mapped[str] = mapped_column(String(200))
    filename: Mapped[str] = mapped_column(String(255))
    """The name it was uploaded with."""
    file_path: Mapped[str] = mapped_column(String(500))
    """Relative to STORAGE_DIR."""
    mime: Mapped[str] = mapped_column(String(100))
    size_bytes: Mapped[int]
    language: Mapped[Locale | None] = mapped_column(pg_enum(Locale, "ui_locale"))
    status: Mapped[DocumentStatus] = mapped_column(
        pg_enum(DocumentStatus, "document_status"),
        server_default=DocumentStatus.UPLOADED.value,
    )
    pages: Mapped[int | None]
    chunks: Mapped[int | None]
    embedding_model: Mapped[str | None] = mapped_column(String(100))
    error: Mapped[str | None] = mapped_column(Text)
    uploaded_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    created_at: Mapped[CreatedAt]


class DocumentChunk(Base):
    __tablename__ = "document_chunks"
    __table_args__ = (
        Index("ix_document_chunks_document_id", "document_id"),
        Index(
            "ix_document_chunks_embedding",
            "embedding",
            postgresql_using="hnsw",
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
        Index("ix_document_chunks_tsv", "tsv", postgresql_using="gin"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    document_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"))
    chunk_index: Mapped[int]
    page: Mapped[int | None]
    heading: Mapped[str | None] = mapped_column(String(300))
    content: Mapped[str] = mapped_column(Text)
    tokens: Mapped[int]
    """Approximate (characters / 4)."""
    embedding: Mapped[list[float]] = mapped_column(Vector(EMBEDDING_DIMS))
    # 'simple' config: Postgres has no Kazakh stemmer, and 'simple' works for RU/KK/EN alike.
    tsv: Mapped[str] = mapped_column(
        TSVECTOR,
        Computed("to_tsvector('simple', coalesce(heading, '') || ' ' || content)", persisted=True),
    )
