"""Lab sessions: the workspace's view of one attempt, and saving answer drafts."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, HTTPException, status

from app.assessment.answers import check_answer
from app.core.deps import CurrentUser, SessionDep
from app.labs.access import get_session_for
from app.models.enums import SessionStatus

from .schemas import DraftIn, DraftOut, DraftValue, SessionOut
from .service import build_session_out

router = APIRouter(prefix="/api/sessions", tags=["sessions"])


@router.get("/{session_id}", response_model=SessionOut)
async def get_session(session_id: uuid.UUID, user: CurrentUser, session: SessionDep) -> SessionOut:
    """Everything the workspace needs: variant params, twin schema, tasks, runs, drafts."""
    lab_session, ctx = await get_session_for(session, user, session_id)
    return await build_session_out(session, lab_session, ctx)


@router.put("/{session_id}/draft", response_model=DraftOut)
async def save_draft(
    session_id: uuid.UUID, body: DraftIn, user: CurrentUser, session: SessionDep
) -> DraftOut:
    """Replace the answer drafts of an active session (the student's own only)."""
    lab_session, ctx = await get_session_for(session, user, session_id)
    if lab_session.student_id != user.id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only the student can edit answers")
    if lab_session.status is not SessionStatus.ACTIVE:
        raise HTTPException(status.HTTP_409_CONFLICT, "This session is no longer active")

    tasks = {task.id: task for task in ctx.lab.tasks}
    drafts: dict[str, DraftValue] = {}
    for task_id, value in body.answers.items():
        task = tasks.get(task_id)
        if task is None:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT, f"Task {task_id} is not in this lab"
            )
        check_answer(task, value)
        drafts[str(task_id)] = value

    lab_session.draft_answers = drafts
    await session.commit()
    return DraftOut(draft_answers=drafts, saved_at=datetime.now(UTC))
