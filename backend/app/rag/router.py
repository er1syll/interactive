"""Course materials API: teachers upload, everyone in the course reads (docs/08 §2).

GET    /api/courses                          courses the caller teaches or studies
GET    /api/courses/{id}/documents           materials (students: ready ones)
POST   /api/courses/{id}/documents           upload (teacher) → 202, processed in the background
GET    /api/documents/{id}/file              the file itself (PDFs open at #page=N)
POST   /api/documents/{id}/reprocess         index again (teacher), e.g. after a model change
DELETE /api/documents/{id}                   remove (teacher)
"""

from __future__ import annotations

import uuid
from pathlib import Path

import anyio
from fastapi import APIRouter, File, Form, HTTPException, Request, Response, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import func, select

from app.core.config import get_settings
from app.core.deps import CurrentUser, SessionDep
from app.core.jobs import BackgroundJobs
from app.labs.access import not_found
from app.llm.embeddings import Embedder
from app.models import Document
from app.models.enums import DocumentStatus

from .access import course_role, visible_courses
from .extract import DOCX, PDF, TYPES
from .ingest import process_document
from .schemas import CourseOut, DocumentOut

router = APIRouter(tags=["materials"])

READ_CHUNK = 1 << 20
MAX_TITLE = 200


def _embedder(request: Request) -> Embedder:
    embedder: Embedder = request.app.state.embedder
    return embedder


def _out(document: Document, embedder: Embedder) -> DocumentOut:
    out = DocumentOut.model_validate(document)
    out.needs_reindex = (
        document.status is DocumentStatus.READY and document.embedding_model != embedder.model
    )
    return out


def start_processing(request: Request, document_id: uuid.UUID) -> None:
    jobs: BackgroundJobs = request.app.state.jobs
    jobs.spawn(
        process_document(document_id, _embedder(request), get_settings().storage_dir),
        name=f"ingest-{document_id}",
    )


@router.get("/api/courses", response_model=list[CourseOut])
async def list_courses(user: CurrentUser, session: SessionDep) -> list[CourseOut]:
    out = []
    for course, role in await visible_courses(session, user):
        query = select(func.count()).select_from(Document).where(Document.course_id == course.id)
        if role == "student":
            query = query.where(Document.status == DocumentStatus.READY)
        out.append(
            CourseOut(
                id=course.id,
                code=course.code,
                title=course.title,
                role=role,
                documents=await session.scalar(query) or 0,
            )
        )
    return out


@router.get("/api/courses/{course_id}/documents", response_model=list[DocumentOut])
async def list_documents(
    course_id: uuid.UUID, request: Request, user: CurrentUser, session: SessionDep
) -> list[DocumentOut]:
    _, role = await course_role(session, user, course_id)
    query = select(Document).where(Document.course_id == course_id)
    if role == "student":
        query = query.where(Document.status == DocumentStatus.READY)
    documents = await session.scalars(query.order_by(Document.created_at))
    return [_out(d, _embedder(request)) for d in documents]


@router.post(
    "/api/courses/{course_id}/documents",
    response_model=DocumentOut,
    status_code=status.HTTP_202_ACCEPTED,
    responses={
        413: {"description": "File too large"},
        415: {"description": "Not a PDF, DOCX, Markdown or text file"},
    },
)
async def upload_document(
    course_id: uuid.UUID,
    request: Request,
    user: CurrentUser,
    session: SessionDep,
    file: UploadFile = File(...),
    title: str | None = Form(default=None, max_length=MAX_TITLE),
) -> DocumentOut:
    """Store the file; extraction, chunking and embedding run in the background."""
    _, role = await course_role(session, user, course_id)
    if role != "teacher":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only teachers can upload materials")
    filename = Path(file.filename or "").name[:255]
    extension = Path(filename).suffix.lower()
    mime = TYPES.get(extension)
    if mime is None:
        raise HTTPException(
            status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, "Upload a PDF, DOCX, Markdown or text file"
        )

    settings = get_settings()
    limit = settings.max_upload_mb * 1024 * 1024
    document_id = uuid.uuid4()
    relative = f"{course_id}/{document_id}{extension}"
    path = settings.storage_dir / relative
    await anyio.Path(path.parent).mkdir(parents=True, exist_ok=True)
    size = 0
    head = b""
    async with await anyio.open_file(path, "wb") as out:
        while chunk := await file.read(READ_CHUNK):
            size += len(chunk)
            if size > limit:
                break
            head = head or chunk[:8]
            await out.write(chunk)
    problem = None
    if size > limit:
        too_big = f"The file is over {settings.max_upload_mb} MB"
        problem = (status.HTTP_413_CONTENT_TOO_LARGE, too_big)
    elif size == 0:
        problem = (status.HTTP_422_UNPROCESSABLE_CONTENT, "The file is empty")
    elif (mime == PDF and not head.startswith(b"%PDF")) or (
        mime == DOCX and not head.startswith(b"PK")
    ):
        problem = (status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, f"This is not a real {extension} file")
    if problem:
        await anyio.Path(path).unlink(missing_ok=True)
        raise HTTPException(*problem)

    document = Document(
        id=document_id,
        course_id=course_id,
        title=(title or "").strip()[:MAX_TITLE] or Path(filename).stem[:MAX_TITLE] or "Material",
        filename=filename,
        file_path=relative,
        mime=mime,
        size_bytes=size,
        uploaded_by=user.id,
    )
    session.add(document)
    await session.commit()
    await session.refresh(document)
    start_processing(request, document.id)
    return _out(document, _embedder(request))


async def _document_for(
    session: SessionDep, user: CurrentUser, document_id: uuid.UUID, *, manage: bool
) -> Document:
    document = await session.get(Document, document_id)
    if document is None:
        raise not_found("Document not found")
    try:
        _, role = await course_role(session, user, document.course_id)
    except HTTPException:
        raise not_found("Document not found") from None
    if role == "student" and (manage or document.status is not DocumentStatus.READY):
        raise not_found("Document not found")
    return document


@router.get("/api/documents/{document_id}/file", response_class=FileResponse)
async def document_file(
    document_id: uuid.UUID, user: CurrentUser, session: SessionDep
) -> FileResponse:
    document = await _document_for(session, user, document_id, manage=False)
    path = get_settings().storage_dir / document.file_path
    if not await anyio.Path(path).exists():
        raise not_found("The file is missing on the server")
    return FileResponse(
        path,
        media_type=document.mime,
        filename=document.filename,
        content_disposition_type="inline",
    )


@router.post(
    "/api/documents/{document_id}/reprocess",
    response_model=DocumentOut,
    status_code=status.HTTP_202_ACCEPTED,
)
async def reprocess_document(
    document_id: uuid.UUID, request: Request, user: CurrentUser, session: SessionDep
) -> DocumentOut:
    document = await _document_for(session, user, document_id, manage=True)
    if document.status is DocumentStatus.PROCESSING:
        raise HTTPException(status.HTTP_409_CONFLICT, "This document is being processed")
    document.status = DocumentStatus.UPLOADED
    document.error = None
    await session.commit()
    start_processing(request, document.id)
    return _out(document, _embedder(request))


@router.delete(
    "/api/documents/{document_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
)
async def delete_document(
    document_id: uuid.UUID, user: CurrentUser, session: SessionDep
) -> Response:
    document = await _document_for(session, user, document_id, manage=True)
    path = get_settings().storage_dir / document.file_path
    await session.delete(document)
    await session.commit()
    await anyio.Path(path).unlink(missing_ok=True)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
