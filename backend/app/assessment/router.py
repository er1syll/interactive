"""Teacher view: progress and submissions of every student in an assignment's group."""

from __future__ import annotations

import uuid
from collections import defaultdict
from datetime import datetime

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select

from app.core.deps import CurrentUser, SessionDep
from app.labs.access import get_assignment_for, progress_status, teaches
from app.labs.schemas import Progress
from app.models import GroupMember, LabSession, Submission, User
from app.models.enums import Role, SubmissionStatus
from app.users.schemas import UserBrief

router = APIRouter(prefix="/api/assignments", tags=["assessment"])


class SubmissionBrief(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    submitted_at: datetime
    auto_score: float | None
    final_score: float | None
    is_late: bool
    status: SubmissionStatus


class StudentRow(BaseModel):
    student: UserBrief
    progress: Progress
    attempts_used: int
    last_started_at: datetime | None
    submission: SubmissionBrief | None
    """Latest submission, if any."""


class AssignmentSubmissionsOut(BaseModel):
    assignment_id: uuid.UUID
    max_score: float
    rows: list[StudentRow]


@router.get("/{assignment_id}/submissions", response_model=AssignmentSubmissionsOut)
async def assignment_submissions(
    assignment_id: uuid.UUID, user: CurrentUser, session: SessionDep
) -> AssignmentSubmissionsOut:
    """One row per student in the group, including those who haven't started."""
    ctx = await get_assignment_for(session, user, assignment_id)
    if not teaches(user, ctx):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only the teacher can see this")

    students = list(
        await session.scalars(
            select(User)
            .join(GroupMember, GroupMember.user_id == User.id)
            .where(GroupMember.group_id == ctx.group.id, User.role == Role.STUDENT)
            .order_by(User.full_name)
        )
    )
    sessions: dict[uuid.UUID, list[LabSession]] = defaultdict(list)
    for lab_session in await session.scalars(
        select(LabSession).where(LabSession.assignment_id == ctx.assignment.id)
    ):
        sessions[lab_session.student_id].append(lab_session)
    latest: dict[uuid.UUID, Submission] = {}
    for submission in await session.scalars(
        select(Submission)
        .where(Submission.assignment_id == ctx.assignment.id)
        .order_by(Submission.submitted_at)
    ):
        latest[submission.student_id] = submission

    rows = []
    for student in students:
        mine = sessions.get(student.id, [])
        last = latest.get(student.id)
        rows.append(
            StudentRow(
                student=UserBrief.model_validate(student),
                progress=progress_status([s.status for s in mine]),
                attempts_used=len(mine),
                last_started_at=max((s.started_at for s in mine), default=None),
                submission=SubmissionBrief.model_validate(last) if last else None,
            )
        )
    return AssignmentSubmissionsOut(
        assignment_id=ctx.assignment.id,
        max_score=sum(task.points for task in ctx.lab.tasks),
        rows=rows,
    )
