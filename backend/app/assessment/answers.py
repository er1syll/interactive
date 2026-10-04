"""Checking the shape of a student's answer (drafts and submissions)."""

from __future__ import annotations

import math

from fastapi import HTTPException, status

from app.models import LabTask
from app.models.enums import TaskType
from app.sessions.schemas import DraftValue

MAX_TEXT_ANSWER = 5000


def check_answer(task: LabTask, value: DraftValue) -> None:
    """Raise 422 if ``value`` can't be an answer to ``task`` (None, "no answer", always can)."""
    if value is None:
        return

    def invalid(reason: str) -> HTTPException:
        return HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, f"Task {task.order_index}: {reason}"
        )

    if task.type in (TaskType.NUMERIC, TaskType.OBSERVATION):
        if isinstance(value, bool) or not isinstance(value, int | float):
            raise invalid("answer must be a number")
        if not math.isfinite(value):
            raise invalid("answer must be a finite number")
    elif task.type is TaskType.CHOICE:
        if isinstance(value, bool) or not isinstance(value, int):
            raise invalid("answer must be the index of a choice")
        if not 0 <= value < len(task.choices or []):
            raise invalid("no such choice")
    elif task.type is TaskType.TEXT:
        if not isinstance(value, str) or len(value) > MAX_TEXT_ANSWER:
            raise invalid(f"answer must be text of at most {MAX_TEXT_ANSWER} characters")
