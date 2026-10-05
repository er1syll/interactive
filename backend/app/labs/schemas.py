from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict

from app.models.enums import LabMode, SessionMode, SessionStatus, TaskType, TutorMode
from app.users.schemas import GroupOut

Progress = Literal["not_started", "in_progress", "submitted", "graded", "abandoned"]


class CourseBrief(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    code: str
    title: str


class LabBrief(BaseModel):
    id: uuid.UUID
    slug: str
    title: str
    twin_key: str
    mode: LabMode


class TaskPublic(BaseModel):
    """A task as students see it: no answer expression, no correct choice."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    order_index: int
    type: TaskType
    prompt_md: str
    choices: list[str] | None
    points: float


class LabDetail(LabBrief):
    objectives_md: str
    instructions_md: str
    time_limit_min: int | None
    tasks: list[TaskPublic]


class SessionBrief(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    attempt_no: int
    status: SessionStatus
    started_at: datetime
    ended_at: datetime | None
    submission_id: uuid.UUID | None = None
    score: float | None = None
    """Score of this attempt's submission, if submitted."""


class AssignmentSummary(BaseModel):
    id: uuid.UUID
    lab: LabBrief
    course: CourseBrief
    group: GroupOut
    opens_at: datetime
    due_at: datetime
    tutor_mode: TutorMode
    max_attempts: int
    max_score: float
    is_open: bool
    is_overdue: bool
    my_progress: Progress | None = None
    """Students only."""
    attempts_used: int | None = None
    """Students only."""
    my_score: float | None = None
    """Students only: score of the latest submission."""


class AssignmentDetail(AssignmentSummary):
    lab: LabDetail
    my_sessions: list[SessionBrief] = []


class StartSessionIn(BaseModel):
    mode: SessionMode = SessionMode.SIMULATION
