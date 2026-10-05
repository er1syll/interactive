"""Submitting a lab session (instant auto-grading) and viewing a submission."""

from __future__ import annotations

import asyncio
import logging
import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, HTTPException, Request, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from twinlab_engine import MODELS

from app.core.deps import CurrentUser, SessionDep
from app.labs.access import AssignmentContext, get_session_for, not_found, teaches
from app.labs.schemas import TaskPublic
from app.models import (
    LabSession,
    LabVariant,
    Submission,
    SubmissionAnswer,
    TutorConversation,
    User,
)
from app.models.enums import SessionStatus, SubmissionStatus
from app.sessions.schemas import DraftValue, TwinOut
from app.twins.live import LiveRegistry
from app.users.schemas import UserBrief

from .answers import check_answer
from .grading import grade
from .schemas import AnswerOut, ExpectedOut, SubmissionOut, SubmitIn

log = logging.getLogger("twinlab.assessment")

router = APIRouter(tags=["assessment"])


@router.post(
    "/api/sessions/{session_id}/submission",
    response_model=SubmissionOut,
    status_code=status.HTTP_201_CREATED,
    responses={409: {"description": "The session was already submitted"}},
)
async def submit(
    session_id: uuid.UUID,
    request: Request,
    user: CurrentUser,
    session: SessionDep,
    body: SubmitIn | None = None,
) -> SubmissionOut:
    """Submit the student's answers: graded at once against their own variant.

    The session ends (status ``graded``, or ``submitted`` if some task needs the
    teacher), its live run stops and every open tab becomes read-only. Submitting
    after the due date is allowed and marked as late.
    """
    body = body or SubmitIn()
    lab_session, ctx = await get_session_for(session, user, session_id)
    if lab_session.student_id != user.id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only the student can submit")
    # Lock the row: a double click must not grade the same attempt twice.
    await session.refresh(lab_session, with_for_update=True)
    if lab_session.status is not SessionStatus.ACTIVE:
        raise HTTPException(status.HTTP_409_CONFLICT, "This session is no longer active")

    answers: dict[str, DraftValue] = (
        {str(task_id): value for task_id, value in body.answers.items()}
        if body.answers is not None
        else dict(lab_session.draft_answers)
    )
    tasks = sorted(ctx.lab.tasks, key=lambda t: t.order_index)
    unknown = set(answers) - {str(task.id) for task in tasks}
    if unknown:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, f"Task {min(unknown)} is not in this lab"
        )
    for task in tasks:
        check_answer(task, answers.get(str(task.id)))

    model_cls = MODELS.get(ctx.twin.key)
    variant = await session.get(LabVariant, lab_session.variant_id)
    if model_cls is None or variant is None:
        raise HTTPException(status.HTTP_409_CONFLICT, f"Twin {ctx.twin.key!r} is not available")
    results = grade(model_cls, variant.params, tasks, answers)

    now = datetime.now(UTC)
    fully_graded = all(result.is_correct is not None for result in results)
    auto_score = sum(result.score for result in results)
    submission = Submission(
        session_id=lab_session.id,
        student_id=user.id,
        assignment_id=ctx.assignment.id,
        conclusion_md=body.conclusion_md,
        auto_score=auto_score,
        final_score=auto_score if fully_graded else None,
        is_late=now > ctx.assignment.due_at,
        status=SubmissionStatus.AUTO_GRADED,
        submitted_at=now,
    )
    session.add(submission)
    await session.flush()
    session.add_all(
        SubmissionAnswer(
            submission_id=submission.id,
            task_id=result.task_id,
            answer=result.answer,
            expected=result.expected,
            is_correct=result.is_correct,
            score=result.score,
            feedback=result.feedback,
        )
        for result in results
    )
    lab_session.status = SessionStatus.GRADED if fully_graded else SessionStatus.SUBMITTED
    lab_session.ended_at = now
    lab_session.draft_answers = {str(task.id): answers.get(str(task.id)) for task in tasks}
    await session.commit()

    live: LiveRegistry = request.app.state.live
    try:
        # Shielded: the run must stop even if the client goes away mid-request.
        await asyncio.shield(
            live.spawn(
                live.close_session(lab_session.id, lab_session.status),
                name=f"close-{lab_session.id}",
            )
        )
    except Exception:  # the submission is saved; a stuck run stops on its time limit
        log.exception("session %s: could not close the live run", lab_session.id)

    return await build_submission_out(session, submission, lab_session, ctx, user)


@router.get("/api/submissions/{submission_id}", response_model=SubmissionOut)
async def get_submission(
    submission_id: uuid.UUID, user: CurrentUser, session: SessionDep
) -> SubmissionOut:
    """A graded submission: the student's own, or one the teacher's group made."""
    submission = await session.get(Submission, submission_id)
    if submission is None:
        raise not_found("Submission not found")
    try:
        lab_session, ctx = await get_session_for(session, user, submission.session_id)
    except HTTPException:
        raise not_found("Submission not found") from None
    return await build_submission_out(session, submission, lab_session, ctx, user)


async def build_submission_out(
    session: AsyncSession,
    submission: Submission,
    lab_session: LabSession,
    ctx: AssignmentContext,
    viewer: User,
) -> SubmissionOut:
    student = await session.get(User, submission.student_id)
    variant = await session.get(LabVariant, lab_session.variant_id)
    if student is None or variant is None:  # guarded by foreign keys
        raise LookupError("submission without student or variant")
    rows = {
        row.task_id: row
        for row in await session.scalars(
            select(SubmissionAnswer).where(SubmissionAnswer.submission_id == submission.id)
        )
    }
    attempts_used = await session.scalar(
        select(func.count())
        .select_from(LabSession)
        .where(
            LabSession.assignment_id == ctx.assignment.id,
            LabSession.student_id == submission.student_id,
        )
    )
    tutor_conversation_id = await session.scalar(
        select(TutorConversation.id).where(TutorConversation.session_id == lab_session.id)
    )
    # Students see the correct values only after the due date, so they can't pass
    # them to classmates who haven't submitted yet (each has a different variant,
    # but the method would leak).
    expected_visible = teaches(viewer, ctx) or datetime.now(UTC) > ctx.assignment.due_at

    answers = []
    for task in sorted(ctx.lab.tasks, key=lambda t: t.order_index):
        row = rows.get(task.id)
        answers.append(
            AnswerOut(
                task=TaskPublic.model_validate(task),
                answer=row.answer if row else None,
                is_correct=row.is_correct if row else None,
                score=row.score if row else 0.0,
                expected=(
                    ExpectedOut.model_validate(row.expected)
                    if row and row.expected and expected_visible
                    else None
                ),
                feedback=row.feedback if row else None,
            )
        )

    return SubmissionOut(
        id=submission.id,
        session_id=lab_session.id,
        assignment_id=ctx.assignment.id,
        lab_title=ctx.lab.title,
        student=UserBrief.model_validate(student),
        attempt_no=lab_session.attempt_no,
        attempts_used=attempts_used or 0,
        max_attempts=ctx.assignment.max_attempts,
        submitted_at=submission.submitted_at,
        due_at=ctx.assignment.due_at,
        is_late=submission.is_late,
        status=submission.status,
        session_status=lab_session.status,
        auto_score=submission.auto_score,
        final_score=submission.final_score,
        max_score=sum(task.points for task in ctx.lab.tasks),
        conclusion_md=submission.conclusion_md,
        teacher_comment=submission.teacher_comment,
        expected_visible=expected_visible,
        variant_params=variant.params,
        twin=TwinOut.model_validate(ctx.twin),
        answers=answers,
        tutor_conversation_id=tutor_conversation_id,
    )
