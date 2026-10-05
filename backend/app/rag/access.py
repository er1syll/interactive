"""Who may see a course's materials.

- Teacher side: admins, the course owner, and teachers who assigned one of its labs
  (they upload and manage materials).
- Student side: members of a group with an assignment of a published lab of the
  course (they see ready materials, and the tutor searches them).
"""

from __future__ import annotations

import uuid
from typing import Literal

from sqlalchemy import Select, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.labs.access import not_found
from app.models import Assignment, Course, GroupMember, Lab, Module, User
from app.models.enums import LabStatus, Role

CourseRole = Literal["teacher", "student"]


def _assignments_of(course_id: uuid.UUID) -> Select[uuid.UUID]:
    return (
        select(Assignment.id)
        .join(Lab, Assignment.lab_id == Lab.id)
        .join(Module, Lab.module_id == Module.id)
        .where(Module.course_id == course_id)
    )


async def course_role(
    db: AsyncSession, user: User, course_id: uuid.UUID
) -> tuple[Course, CourseRole]:
    course = await db.get(Course, course_id)
    if course is None:
        raise not_found("Course not found")
    if user.role is Role.ADMIN or course.owner_id == user.id:
        return course, "teacher"
    query = _assignments_of(course_id)
    if user.role is Role.TEACHER:
        if await db.scalar(query.where(Assignment.assigned_by == user.id).limit(1)):
            return course, "teacher"
    elif user.role is Role.STUDENT:
        studying = query.join(
            GroupMember,
            (GroupMember.group_id == Assignment.group_id) & (GroupMember.user_id == user.id),
        ).where(Lab.status == LabStatus.PUBLISHED)
        if await db.scalar(studying.limit(1)):
            return course, "student"
    raise not_found("Course not found")


async def visible_courses(db: AsyncSession, user: User) -> list[tuple[Course, CourseRole]]:
    in_course = (
        select(Course)
        .join(Module, Module.course_id == Course.id)
        .join(Lab, Lab.module_id == Module.id)
        .join(Assignment, Assignment.lab_id == Lab.id)
    )
    if user.role is Role.ADMIN:
        courses = await db.scalars(select(Course).order_by(Course.code))
        return [(course, "teacher") for course in courses]
    if user.role is Role.TEACHER:
        owned = select(Course.id).where(Course.owner_id == user.id)
        assigned = in_course.where(Assignment.assigned_by == user.id).with_only_columns(Course.id)
        courses = await db.scalars(
            select(Course)
            .where(or_(Course.id.in_(owned), Course.id.in_(assigned)))
            .order_by(Course.code)
        )
        return [(course, "teacher") for course in courses]
    studied = (
        in_course.join(
            GroupMember,
            (GroupMember.group_id == Assignment.group_id) & (GroupMember.user_id == user.id),
        )
        .where(Lab.status == LabStatus.PUBLISHED)
        .with_only_columns(Course.id)
    )
    courses = await db.scalars(select(Course).where(Course.id.in_(studied)).order_by(Course.code))
    return [(course, "student") for course in courses]
