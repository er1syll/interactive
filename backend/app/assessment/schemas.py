from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.labs.schemas import TaskPublic
from app.models import Submission
from app.models.enums import SessionStatus, SubmissionStatus
from app.sessions.schemas import DraftValue, TwinOut
from app.users.schemas import UserBrief

MAX_CONCLUSION = 10_000


def submission_score(submission: Submission) -> float | None:
    """The score that counts: the teacher's final score, else the automatic one."""
    return submission.final_score if submission.final_score is not None else submission.auto_score


class SubmissionBrief(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    submitted_at: datetime
    auto_score: float | None
    final_score: float | None
    is_late: bool
    status: SubmissionStatus


class SubmitIn(BaseModel):
    answers: dict[uuid.UUID, DraftValue] | None = Field(default=None, max_length=100)
    """Task id → final answer. Left out: the saved draft is submitted."""
    conclusion_md: str | None = Field(default=None, max_length=MAX_CONCLUSION)


class ExpectedOut(BaseModel):
    value: float | None = None
    """Numeric tasks: the correct value for this student's variant."""
    tolerance: float | None = None
    """Numeric tasks: accepted deviation, in the answer's units."""
    tolerance_pct: float | None = None
    choice: int | None = None
    """Choice tasks: index of the correct choice."""


class AnswerOut(BaseModel):
    task: TaskPublic
    answer: DraftValue
    is_correct: bool | None
    """``None``: graded by the teacher (text tasks), not yet reviewed."""
    score: float
    expected: ExpectedOut | None
    """Shown to the teacher, and to the student only after the due date."""
    feedback: str | None


class SubmissionOut(BaseModel):
    id: uuid.UUID
    session_id: uuid.UUID
    assignment_id: uuid.UUID
    lab_title: str
    student: UserBrief
    attempt_no: int
    attempts_used: int
    max_attempts: int
    submitted_at: datetime
    due_at: datetime
    is_late: bool
    status: SubmissionStatus
    session_status: SessionStatus
    auto_score: float | None
    final_score: float | None
    max_score: float
    conclusion_md: str | None
    teacher_comment: str | None
    expected_visible: bool
    variant_params: dict[str, float]
    twin: TwinOut
    answers: list[AnswerOut]
    tutor_conversation_id: uuid.UUID | None
    """The AI tutor chat of this attempt, if the student used it."""
