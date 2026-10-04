"""Assignments: list, detail, and starting (or resuming) a lab session."""

from __future__ import annotations

import uuid
from collections import defaultdict
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from twinlab_engine import MODELS

from app.assessment.schemas import submission_score
from app.core.deps import CurrentUser, SessionDep, require_role
from app.models import Assignment, LabSession, LabVariant, Submission, User
from app.models.enums import Role, SessionMode, SessionStatus
from app.sessions.schemas import SessionOut
from app.sessions.service import build_session_out

from .access import context_from_row, get_assignment_for, progress_status, visible_assignments
from .schemas import AssignmentDetail, AssignmentSummary, SessionBrief, StartSessionIn
from .variants import build_variant
from .views import assignment_summary, lab_detail

router = APIRouter(prefix="/api/assignments", tags=["assignments"])


@router.get("", response_model=list[AssignmentSummary])
async def list_assignments(user: CurrentUser, session: SessionDep) -> list[AssignmentSummary]:
    """Assignments visible to the caller, nearest deadline first.

    Students: their groups' assignments, with their progress. Teachers: ones they
    assigned or in courses they own. Admins: all.
    """
    rows = (await session.execute(visible_assignments(user).order_by(Assignment.due_at))).all()
    contexts = [context_from_row(row) for row in rows]
    summaries = [assignment_summary(ctx) for ctx in contexts]

    if user.role is Role.STUDENT and contexts:
        ids = [ctx.assignment.id for ctx in contexts]
        sessions = await session.scalars(
            select(LabSession).where(
                LabSession.student_id == user.id, LabSession.assignment_id.in_(ids)
            )
        )
        by_assignment: dict[uuid.UUID, list[SessionStatus]] = defaultdict(list)
        for lab_session in sessions:
            by_assignment[lab_session.assignment_id].append(lab_session.status)
        latest = await _latest_submissions(session, user.id, ids)
        for summary in summaries:
            statuses = by_assignment.get(summary.id, [])
            summary.my_progress = progress_status(statuses)
            summary.attempts_used = len(statuses)
            if summary.id in latest:
                summary.my_score = submission_score(latest[summary.id])
    return summaries


@router.get("/{assignment_id}", response_model=AssignmentDetail)
async def get_assignment(
    assignment_id: uuid.UUID, user: CurrentUser, session: SessionDep
) -> AssignmentDetail:
    ctx = await get_assignment_for(session, user, assignment_id)
    detail = AssignmentDetail(
        **assignment_summary(ctx).model_dump(exclude={"lab"}),
        lab=lab_detail(ctx.lab, ctx.twin),
    )
    if user.role is Role.STUDENT:
        mine = list(
            await session.scalars(
                select(LabSession)
                .where(
                    LabSession.assignment_id == ctx.assignment.id, LabSession.student_id == user.id
                )
                .order_by(LabSession.attempt_no)
            )
        )
        submissions = {
            sub.session_id: sub
            for sub in await session.scalars(
                select(Submission).where(Submission.session_id.in_([s.id for s in mine]))
            )
        }
        detail.my_sessions = []
        for lab_session in mine:
            brief = SessionBrief.model_validate(lab_session)
            if lab_session.id in submissions:
                brief.submission_id = submissions[lab_session.id].id
                brief.score = submission_score(submissions[lab_session.id])
            detail.my_sessions.append(brief)
        detail.my_progress = progress_status([s.status for s in mine])
        detail.attempts_used = len(mine)
        latest = await _latest_submissions(session, user.id, [ctx.assignment.id])
        if ctx.assignment.id in latest:
            detail.my_score = submission_score(latest[ctx.assignment.id])
    return detail


async def _latest_submissions(
    session: SessionDep, student_id: uuid.UUID, assignment_ids: list[uuid.UUID]
) -> dict[uuid.UUID, Submission]:
    """Each assignment's latest submission by this student."""
    latest: dict[uuid.UUID, Submission] = {}
    for submission in await session.scalars(
        select(Submission)
        .where(Submission.student_id == student_id, Submission.assignment_id.in_(assignment_ids))
        .order_by(Submission.submitted_at)
    ):
        latest[submission.assignment_id] = submission
    return latest


@router.post(
    "/{assignment_id}/sessions",
    response_model=SessionOut,
    status_code=status.HTTP_201_CREATED,
    responses={
        200: {"description": "An active session already existed and was resumed"},
        409: {"description": "Not open yet, no attempts left, or mode not available"},
    },
)
async def start_session(
    assignment_id: uuid.UUID,
    response: Response,
    session: SessionDep,
    body: StartSessionIn | None = None,
    user: User = Depends(require_role(Role.STUDENT)),
) -> SessionOut:
    """Resume the student's active session, or start a new attempt.

    The first attempt also creates the student's variant (their own parameter values).
    """
    ctx = await get_assignment_for(session, user, assignment_id)
    mode = body.mode if body else SessionMode.SIMULATION
    if mode is not SessionMode.SIMULATION:
        raise HTTPException(status.HTTP_409_CONFLICT, "Hardware mode is not available yet")
    if ctx.assignment.opens_at > datetime.now(UTC):
        raise HTTPException(status.HTTP_409_CONFLICT, "This assignment is not open yet")

    active = await _active_session(session, ctx.assignment.id, user.id)
    if active is not None:
        response.status_code = status.HTTP_200_OK
        return await build_session_out(session, active, ctx)

    attempts = len(
        list(
            await session.scalars(
                select(LabSession.id).where(
                    LabSession.assignment_id == ctx.assignment.id,
                    LabSession.student_id == user.id,
                )
            )
        )
    )
    if attempts >= ctx.assignment.max_attempts:
        raise HTTPException(status.HTTP_409_CONFLICT, "No attempts left for this assignment")

    model_cls = MODELS.get(ctx.twin.key)
    if model_cls is None:
        raise HTTPException(status.HTTP_409_CONFLICT, f"Twin {ctx.twin.key!r} is not available")

    try:
        variant = await session.scalar(
            select(LabVariant).where(
                LabVariant.assignment_id == ctx.assignment.id, LabVariant.student_id == user.id
            )
        )
        if variant is None:
            params, seed = build_variant(
                model_cls, ctx.lab.variant_rules, ctx.lab.fixed_params, ctx.assignment.id, user.id
            )
            variant = LabVariant(
                assignment_id=ctx.assignment.id, student_id=user.id, params=params, seed=seed
            )
            session.add(variant)
            await session.flush()

        lab_session = LabSession(
            assignment_id=ctx.assignment.id,
            student_id=user.id,
            variant_id=variant.id,
            mode=mode,
            attempt_no=attempts + 1,
        )
        session.add(lab_session)
        await session.commit()
    except IntegrityError:
        # Double click: a parallel request created the variant or the session first
        # (Postgres made this one wait, then rejected the duplicate). Resume theirs.
        # Rollback expires every loaded row (the user too), so reload before use.
        await session.rollback()
        await session.refresh(user)
        ctx = await get_assignment_for(session, user, assignment_id)
        active = await _active_session(session, ctx.assignment.id, user.id)
        if active is None:
            raise HTTPException(status.HTTP_409_CONFLICT, "Please try again") from None
        response.status_code = status.HTTP_200_OK
        return await build_session_out(session, active, ctx)
    await session.refresh(lab_session)
    return await build_session_out(session, lab_session, ctx)


async def _active_session(
    session: SessionDep, assignment_id: uuid.UUID, student_id: uuid.UUID
) -> LabSession | None:
    return await session.scalar(
        select(LabSession).where(
            LabSession.assignment_id == assignment_id,
            LabSession.student_id == student_id,
            LabSession.status == SessionStatus.ACTIVE,
        )
    )
