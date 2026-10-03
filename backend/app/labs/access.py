"""Who can see which assignment, and loading an assignment with its context.

- Admin: everything.
- Teacher: assignments they assigned, or in courses they own.
- Student: assignments of their groups, if the lab is published.

Anything a user can't see is reported as 404, so ids of other people's
assignments and sessions don't leak.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from fastapi import HTTPException, status
from sqlalchemy import Row, Select, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    Assignment,
    Course,
    Group,
    GroupMember,
    Lab,
    LabSession,
    Module,
    TwinModelRecord,
    User,
)
from app.models.enums import LabStatus, Role, SessionStatus

from .schemas import Progress


@dataclass(frozen=True)
class AssignmentContext:
    assignment: Assignment
    lab: Lab
    course: Course
    group: Group
    twin: TwinModelRecord


def _context_query() -> Select[Assignment, Lab, Course, Group, TwinModelRecord]:
    return (
        select(Assignment, Lab, Course, Group, TwinModelRecord)
        .join(Lab, Assignment.lab_id == Lab.id)
        .join(Module, Lab.module_id == Module.id)
        .join(Course, Module.course_id == Course.id)
        .join(Group, Assignment.group_id == Group.id)
        .join(TwinModelRecord, Lab.twin_model_id == TwinModelRecord.id)
    )


def visible_assignments(
    user: User,
) -> Select[Assignment, Lab, Course, Group, TwinModelRecord]:
    query = _context_query()
    if user.role is Role.ADMIN:
        return query
    if user.role is Role.TEACHER:
        return query.where(or_(Assignment.assigned_by == user.id, Course.owner_id == user.id))
    return query.join(
        GroupMember,
        (GroupMember.group_id == Assignment.group_id) & (GroupMember.user_id == user.id),
    ).where(Lab.status == LabStatus.PUBLISHED)


def context_from_row(
    row: Row[Assignment, Lab, Course, Group, TwinModelRecord],
) -> AssignmentContext:
    assignment, lab, course, group, twin = row
    return AssignmentContext(assignment, lab, course, group, twin)


def teaches(user: User, ctx: AssignmentContext) -> bool:
    if user.role is Role.ADMIN:
        return True
    return user.role is Role.TEACHER and user.id in (
        ctx.assignment.assigned_by,
        ctx.course.owner_id,
    )


def not_found(what: str = "Not found") -> HTTPException:
    return HTTPException(status.HTTP_404_NOT_FOUND, what)


async def get_assignment_for(
    session: AsyncSession, user: User, assignment_id: uuid.UUID
) -> AssignmentContext:
    row = (
        await session.execute(visible_assignments(user).where(Assignment.id == assignment_id))
    ).first()
    if row is None:
        raise not_found("Assignment not found")
    return context_from_row(row)


async def get_session_for(
    session: AsyncSession, user: User, session_id: uuid.UUID
) -> tuple[LabSession, AssignmentContext]:
    """A lab session the user may see: their own, or one they teach."""
    lab_session = await session.get(LabSession, session_id)
    if lab_session is None:
        raise not_found("Session not found")
    row = (
        await session.execute(_context_query().where(Assignment.id == lab_session.assignment_id))
    ).first()
    if row is None:
        raise not_found("Session not found")
    ctx = context_from_row(row)
    if lab_session.student_id != user.id and not teaches(user, ctx):
        raise not_found("Session not found")
    return lab_session, ctx


def progress_status(statuses: list[SessionStatus]) -> Progress:
    """One student's progress on an assignment, from all their sessions."""
    if any(s in (SessionStatus.GRADED, SessionStatus.REVIEWED) for s in statuses):
        return "graded"
    if SessionStatus.SUBMITTED in statuses:
        return "submitted"
    if SessionStatus.ACTIVE in statuses:
        return "in_progress"
    if SessionStatus.ABANDONED in statuses:
        return "abandoned"
    return "not_started"
