from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, StrictFloat, StrictInt, StrictStr

from app.labs.schemas import LabDetail
from app.models.enums import RunStatus, SessionMode, SessionStatus, TutorMode
from app.users.schemas import UserBrief

DraftValue = StrictFloat | StrictInt | StrictStr | None
"""Strict: JSON true/false must not turn into 1/0, and "2" must not turn into a number."""


class TwinOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    key: str
    version: str
    name: str
    domain: str
    param_schema: dict[str, Any]
    signal_schema: list[dict[str, str]]
    input_schema: list[dict[str, str]]


class VariantOut(BaseModel):
    params: dict[str, float]
    """Full parameter set for this student: twin defaults, lab fixed values, variant."""
    locked: list[str]
    """Parameters the student can't change in the workspace."""


class RunBrief(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    status: RunStatus
    started_at: datetime
    ended_at: datetime | None
    metrics: dict[str, Any] | None


class SessionOut(BaseModel):
    id: uuid.UUID
    assignment_id: uuid.UUID
    student: UserBrief
    attempt_no: int
    status: SessionStatus
    mode: SessionMode
    started_at: datetime
    ended_at: datetime | None
    due_at: datetime
    tutor_mode: TutorMode
    draft_answers: dict[str, DraftValue]
    variant: VariantOut
    twin: TwinOut
    lab: LabDetail
    runs: list[RunBrief]
    submission_id: uuid.UUID | None
    """Set once the session is submitted: the results page."""


class DraftIn(BaseModel):
    answers: dict[uuid.UUID, DraftValue] = Field(max_length=100)
    """Task id → answer: a number (numeric), a choice index (choice) or text."""


class DraftOut(BaseModel):
    draft_answers: dict[str, DraftValue]
    saved_at: datetime
