"""Build API views of labs and assignments from ORM rows."""

from __future__ import annotations

from datetime import UTC, datetime

from app.models import Lab, TwinModelRecord
from app.users.schemas import GroupOut

from .access import AssignmentContext
from .schemas import AssignmentSummary, CourseBrief, LabBrief, LabDetail, TaskPublic


def lab_brief(lab: Lab, twin: TwinModelRecord) -> LabBrief:
    return LabBrief(id=lab.id, slug=lab.slug, title=lab.title, twin_key=twin.key, mode=lab.mode)


def lab_detail(lab: Lab, twin: TwinModelRecord) -> LabDetail:
    return LabDetail(
        **lab_brief(lab, twin).model_dump(),
        objectives_md=lab.objectives_md,
        instructions_md=lab.instructions_md,
        time_limit_min=lab.time_limit_min,
        tasks=[TaskPublic.model_validate(task) for task in lab.tasks],
    )


def assignment_summary(ctx: AssignmentContext, now: datetime | None = None) -> AssignmentSummary:
    now = now or datetime.now(UTC)
    return AssignmentSummary(
        id=ctx.assignment.id,
        lab=lab_brief(ctx.lab, ctx.twin),
        course=CourseBrief.model_validate(ctx.course),
        group=GroupOut.model_validate(ctx.group),
        opens_at=ctx.assignment.opens_at,
        due_at=ctx.assignment.due_at,
        tutor_mode=ctx.assignment.tutor_mode,
        max_attempts=ctx.assignment.max_attempts,
        max_score=sum(task.points for task in ctx.lab.tasks),
        is_open=ctx.assignment.opens_at <= now,
        is_overdue=now > ctx.assignment.due_at,
    )
