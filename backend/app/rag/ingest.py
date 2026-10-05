"""Ingestion job: extract → chunk → embed → store (docs/06_ai_modules.md §3.1)."""

from __future__ import annotations

import logging
import uuid
from pathlib import Path

from sqlalchemy import delete
from starlette.concurrency import run_in_threadpool

from app.core.db import SessionLocal
from app.llm import LLMError
from app.llm.embeddings import Embedder
from app.models import Document, DocumentChunk
from app.models.enums import DocumentStatus, Locale

from .chunking import chunk_paragraphs
from .extract import ExtractError, detect_language, extract

log = logging.getLogger("twinlab.rag")


async def process_document(document_id: uuid.UUID, embedder: Embedder, storage_dir: Path) -> None:
    async with SessionLocal() as db:
        document = await db.get(Document, document_id)
        if document is None:
            return  # deleted before the job ran
        document.status = DocumentStatus.PROCESSING
        document.error = None
        await db.commit()
        path, mime = storage_dir / document.file_path, document.mime

    try:
        extracted = await run_in_threadpool(extract, path, mime)
        chunks = chunk_paragraphs(extracted.paragraphs)
        if not chunks:
            raise ExtractError("no text found (a scanned PDF needs OCR first)")
        vectors = await embedder.embed([chunk.embed_text for chunk in chunks])
    except (ExtractError, LLMError, OSError) as exc:
        await _fail(document_id, str(exc))
        return
    except Exception as exc:  # a malformed file can break a parser in many ways
        log.exception("document %s: ingestion failed", document_id)
        await _fail(document_id, f"could not read the file ({type(exc).__name__})")
        return

    language = detect_language(" ".join(chunk.text for chunk in chunks[:20]))
    async with SessionLocal() as db:
        document = await db.get(Document, document_id)
        if document is None:
            return
        await db.execute(delete(DocumentChunk).where(DocumentChunk.document_id == document_id))
        db.add_all(
            DocumentChunk(
                document_id=document_id,
                chunk_index=chunk.index,
                page=chunk.page,
                heading=chunk.heading,
                content=chunk.text,
                tokens=chunk.tokens,
                embedding=vector,
            )
            for chunk, vector in zip(chunks, vectors, strict=True)
        )
        document.status = DocumentStatus.READY
        document.pages = extracted.pages
        document.chunks = len(chunks)
        document.embedding_model = embedder.model
        document.language = Locale(language)
        await db.commit()
    log.info("document %s: %d chunks", document_id, len(chunks))


async def _fail(document_id: uuid.UUID, reason: str) -> None:
    async with SessionLocal() as db:
        document = await db.get(Document, document_id)
        if document is not None:
            document.status = DocumentStatus.FAILED
            document.error = reason[:1000]
            await db.commit()
