"""Shapes of the seed YAML files (``backend/seed_data``)."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.models.enums import LabMode, LabStatus, Locale, Role, TaskType, TutorMode


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class TaskIn(_Strict):
    type: TaskType
    prompt_md: str
    answer_expr: str | None = None
    tolerance_pct: float | None = Field(default=None, gt=0, le=100)
    choices: list[str] | None = None
    correct_choice: int | None = None
    goal_spec: dict[str, Any] | None = None
    rubric: dict[str, Any] | None = None
    points: float = Field(default=1, gt=0)

    @model_validator(mode="after")
    def _complete_for_type(self) -> TaskIn:
        if self.type is TaskType.NUMERIC and (
            self.answer_expr is None or self.tolerance_pct is None
        ):
            raise ValueError("numeric tasks need answer_expr and tolerance_pct")
        if self.type is TaskType.CHOICE:
            if not self.choices or len(self.choices) < 2 or self.correct_choice is None:
                raise ValueError("choice tasks need at least 2 choices and correct_choice")
            if not 0 <= self.correct_choice < len(self.choices):
                raise ValueError("correct_choice is not an index into choices")
        if self.type is TaskType.GOAL and not self.goal_spec:
            raise ValueError("goal tasks need goal_spec")
        return self


class CourseIn(_Strict):
    code: str = Field(max_length=20)
    title: str
    description: str | None = None
    language: Locale = Locale.RU
    owner: str | None = None
    """Email of the owning teacher; skipped if that user doesn't exist."""


class ModuleIn(_Strict):
    title: str
    order: int = Field(default=1, ge=1)


class LabIn(_Strict):
    slug: str = Field(pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$", max_length=80)
    title: str
    twin: str
    mode: LabMode = LabMode.SIMULATION
    status: LabStatus = LabStatus.PUBLISHED
    time_limit_min: int | None = Field(default=None, gt=0)
    objectives_md: str
    instructions_md: str
    variant_rules: dict[str, Any] = Field(default_factory=dict)
    fixed_params: dict[str, float] = Field(default_factory=dict)
    tasks: list[TaskIn] = Field(min_length=1)


class LabFile(_Strict):
    course: CourseIn
    module: ModuleIn
    lab: LabIn


class UserIn(_Strict):
    email: str
    full_name: str
    role: Role


class GroupIn(_Strict):
    name: str = Field(max_length=50)
    year: int | None = None
    students: list[str] = Field(default_factory=list)


class AssignmentIn(_Strict):
    lab: str = Field(pattern=r"^[^/]+/[^/]+$")
    """``COURSE_CODE/lab-slug``."""
    group: str
    assigned_by: str | None = None
    opens_in_days: int = 0
    due_in_days: int = Field(default=30, gt=0)
    tutor_mode: TutorMode = TutorMode.HINTS
    max_attempts: int = Field(default=3, ge=1)


class DemoFile(_Strict):
    users: list[UserIn] = Field(default_factory=list)
    groups: list[GroupIn] = Field(default_factory=list)
    assignments: list[AssignmentIn] = Field(default_factory=list)
