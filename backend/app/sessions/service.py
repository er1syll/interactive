"""Building the session view the workspace needs."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.labs.access import AssignmentContext
from app.labs.views import lab_detail
from app.models import LabSession, LabVariant, Submission, TwinRun, User
from app.users.schemas import UserBrief

from .schemas import RunBrief, SessionOut, TwinOut, VariantOut


async def build_session_out(
    session: AsyncSession, lab_session: LabSession, ctx: AssignmentContext
) -> SessionOut:
    variant = await session.get(LabVariant, lab_session.variant_id)
    student = await session.get(User, lab_session.student_id)
    if variant is None or student is None:  # guarded by foreign keys
        raise LookupError("session without variant or student")
    runs = await session.scalars(
        select(TwinRun).where(TwinRun.session_id == lab_session.id).order_by(TwinRun.started_at)
    )
    submission_id = await session.scalar(
        select(Submission.id).where(Submission.session_id == lab_session.id)
    )
    return SessionOut(
        id=lab_session.id,
        assignment_id=lab_session.assignment_id,
        student=UserBrief.model_validate(student),
        attempt_no=lab_session.attempt_no,
        status=lab_session.status,
        mode=lab_session.mode,
        started_at=lab_session.started_at,
        ended_at=lab_session.ended_at,
        due_at=ctx.assignment.due_at,
        tutor_mode=ctx.assignment.tutor_mode,
        draft_answers=lab_session.draft_answers,
        variant=VariantOut(
            params=variant.params, locked=list(ctx.lab.variant_rules.get("locked", []))
        ),
        twin=TwinOut.model_validate(ctx.twin),
        lab=lab_detail(ctx.lab, ctx.twin),
        runs=[RunBrief.model_validate(run) for run in runs],
        submission_id=submission_id,
    )
