"""Auto-grading: a submission's answers checked against the student's own variant.

- ``numeric`` (and ``observation`` with an ``answer_expr``): the expression is
  evaluated with ``env = variant params ∪ twin.answers_env(params)``; the answer
  is correct if ``|a − e| ≤ tolerance_pct · |e|``.
- ``choice``: the index must match ``correct_choice``.
- ``text``, ``goal`` and other tasks without an automatic check are left for the
  teacher: ``is_correct`` is ``None`` and they score 0 until reviewed.

Each result keeps the expected value next to the answer (for the teacher, for the
student after the due date, and for the thesis' grading statistics).
"""

from __future__ import annotations

import logging
import uuid
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any

from twinlab_engine import TwinModel

from app.models import LabTask
from app.models.enums import TaskType
from app.sessions.schemas import DraftValue

from .expressions import ExpressionError, evaluate

log = logging.getLogger("twinlab.grading")

DEFAULT_TOLERANCE_PCT = 1.0
MIN_ABS_TOLERANCE = 1e-9
"""Used when the expected value is (almost) zero, where a relative tolerance is empty."""
EDGE_SLACK = 1e-9
"""An answer exactly on the tolerance edge must not be lost to float rounding."""

GRADING_ERROR = "grading_error"


@dataclass(frozen=True)
class TaskResult:
    task_id: uuid.UUID
    answer: DraftValue
    expected: dict[str, Any] | None
    is_correct: bool | None
    """``None``: no automatic check, a teacher grades it."""
    score: float
    feedback: str | None = None


def tolerance(expected: float, tolerance_pct: float) -> float:
    """Absolute tolerance for an expected value."""
    return max(abs(expected) * tolerance_pct / 100, MIN_ABS_TOLERANCE)


def within_tolerance(answer: float, expected: float, tolerance_pct: float) -> bool:
    return abs(answer - expected) <= tolerance(expected, tolerance_pct) * (1 + EDGE_SLACK)


def answer_env(model_cls: type[TwinModel], params: Mapping[str, float]) -> dict[str, Any]:
    """Names available to ``answer_expr``: the full params plus the twin's helpers."""
    return model_cls().answers_env(model_cls.validate_params(dict(params)))


def grade_task(task: LabTask, answer: DraftValue, env: Mapping[str, Any]) -> TaskResult:
    if task.type in (TaskType.NUMERIC, TaskType.OBSERVATION) and task.answer_expr:
        try:
            expected = evaluate(task.answer_expr, dict(env))
        except ExpressionError:
            # The seed checks every expression, so this means a broken lab: leave
            # the task to the teacher rather than marking the student wrong.
            log.exception("task %s: cannot evaluate %r", task.id, task.answer_expr)
            return TaskResult(task.id, answer, None, None, 0.0, GRADING_ERROR)
        pct = DEFAULT_TOLERANCE_PCT if task.tolerance_pct is None else task.tolerance_pct
        correct = (
            isinstance(answer, int | float)
            and not isinstance(answer, bool)
            and within_tolerance(answer, expected, pct)
        )
        return TaskResult(
            task.id,
            answer,
            {"value": expected, "tolerance": tolerance(expected, pct), "tolerance_pct": pct},
            correct,
            task.points if correct else 0.0,
        )

    if task.type is TaskType.CHOICE and task.correct_choice is not None:
        correct = (
            isinstance(answer, int)
            and not isinstance(answer, bool)
            and answer == task.correct_choice
        )
        return TaskResult(
            task.id,
            answer,
            {"choice": task.correct_choice},
            correct,
            task.points if correct else 0.0,
        )

    return TaskResult(task.id, answer, None, None, 0.0)


def grade(
    model_cls: type[TwinModel],
    params: Mapping[str, float],
    tasks: Iterable[LabTask],
    answers: Mapping[str, DraftValue],
) -> list[TaskResult]:
    """Grade every task of a lab (a task without an answer is wrong, or pending)."""
    env = answer_env(model_cls, params)
    return [
        grade_task(task, answers.get(str(task.id)), env)
        for task in sorted(tasks, key=lambda t: t.order_index)
    ]
