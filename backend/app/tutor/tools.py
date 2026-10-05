"""Tools the tutor can call (docs/06_ai_modules.md §2.4).

- ``get_run_metrics``: results of the student's finished runs (read-only).
- ``propose_parameters``: suggests new values; the student sees a card and decides.
  Values are checked against the twin's parameter schema before the card is shown.
- ``search_course_materials``: more excerpts from the course's materials (only when
  the course has materials).

Chart highlights come later.
"""

from __future__ import annotations

import uuid
from collections.abc import Awaitable, Callable
from typing import Any

from sqlalchemy import select
from twinlab_engine import TwinModel

from app.core.db import SessionLocal
from app.llm import ToolSpec
from app.models import TwinRun
from app.models.enums import RunStatus

MAX_RUNS = 10


SEARCH_SPEC = ToolSpec(
    name="search_course_materials",
    description=(
        "Search this course's materials (lecture notes, lab manuals) for something the "
        "excerpts you already have don't cover. Returns new numbered excerpts to cite as [n]."
    ),
    parameters={
        "type": "object",
        "properties": {
            "query": {"type": "string", "description": "What to look for, in a few words."}
        },
        "required": ["query"],
        "additionalProperties": False,
    },
)


def tool_specs(
    model_cls: type[TwinModel], locked: list[str], *, materials: bool = False
) -> list[ToolSpec]:
    changeable = [name for name in model_cls.param_schema["properties"] if name not in locked]
    specs = [
        ToolSpec(
            name="get_run_metrics",
            description=(
                "Results of the student's finished runs in this lab session: parameters and "
                "metrics (for example the measured period). 'latest' = the last finished "
                "run, 'all' = up to 10 runs, oldest first."
            ),
            parameters={
                "type": "object",
                "properties": {"which": {"type": "string", "enum": ["latest", "all"]}},
                "required": ["which"],
                "additionalProperties": False,
            },
        ),
        ToolSpec(
            name="propose_parameters",
            description=(
                "Suggest new parameter values so the student can run an experiment that "
                "shows the idea you are explaining. The student sees a card with an Apply "
                "button and decides. Use only the listed parameters, inside their allowed "
                "ranges. Parameters locked by the variant can't be changed."
            ),
            parameters={
                "type": "object",
                "properties": {
                    "changes": {
                        "type": "array",
                        "description": "Parameters to change, at least one.",
                        "items": {
                            "type": "object",
                            "properties": {
                                "name": {"type": "string", "enum": changeable},
                                "value": {"type": "number"},
                            },
                            "required": ["name", "value"],
                            "additionalProperties": False,
                        },
                    },
                    "reason": {
                        "type": "string",
                        "description": "One sentence: what the student should observe.",
                    },
                },
                "required": ["changes", "reason"],
                "additionalProperties": False,
            },
        ),
    ]
    return [*specs, SEARCH_SPEC] if materials else specs


class TutorTools:
    """Runs the tutor's tool calls for one question."""

    def __init__(
        self,
        *,
        session_id: uuid.UUID,
        model_cls: type[TwinModel],
        locked: list[str],
        base_params: dict[str, float],
        search: Callable[[str], Awaitable[dict[str, Any]]] | None = None,
    ) -> None:
        self.session_id = session_id
        self.search = search
        self.model_cls = model_cls
        self.locked = locked
        self.base_params = base_params
        """Current run's values (or the variant's): what a proposal is applied to."""

    async def __call__(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        if name == "get_run_metrics":
            return await self.run_metrics(arguments.get("which") == "all")
        if name == "propose_parameters":
            return self.propose(arguments.get("changes"), str(arguments.get("reason", "")))
        if name == "search_course_materials" and self.search is not None:
            return await self.search(str(arguments.get("query", "")))
        return {"ok": False, "error": f"unknown tool {name!r}"}

    async def run_metrics(self, all_runs: bool) -> dict[str, Any]:
        async with SessionLocal() as db:
            runs = list(
                await db.scalars(
                    select(TwinRun)
                    .where(
                        TwinRun.session_id == self.session_id,
                        TwinRun.status.in_([RunStatus.STOPPED, RunStatus.FAILED]),
                    )
                    .order_by(TwinRun.started_at)
                )
            )
        numbered = [
            {"run": i, "status": r.status.value, "params": r.params, "metrics": r.metrics or {}}
            for i, r in enumerate(runs, start=1)
        ]
        if not numbered:
            return {"ok": True, "runs": [], "note": "No finished runs yet."}
        return {"ok": True, "runs": numbered[-MAX_RUNS:] if all_runs else numbered[-1:]}

    def propose(self, changes: Any, reason: str) -> dict[str, Any]:
        if not isinstance(changes, list) or not changes:
            return {"ok": False, "error": "changes must list at least one parameter"}
        values: dict[str, float] = {}
        for change in changes:
            name = change.get("name") if isinstance(change, dict) else None
            value = change.get("value") if isinstance(change, dict) else None
            if name in self.locked:
                return {"ok": False, "error": f"{name} is locked by the student's variant"}
            if not isinstance(name, str) or not isinstance(value, int | float):
                return {"ok": False, "error": "each change needs a parameter name and a number"}
            values[name] = float(value)
        try:
            self.model_cls.validate_params({**self.base_params, **values})
        except ValueError as exc:
            return {"ok": False, "error": str(exc)}
        live = self.model_cls.live_params()
        proposal = {
            "changes": values,
            "reason": reason.strip()[:300],
            "live": sorted(n for n in values if n in live),
            "needs_reset": sorted(n for n in values if n not in live),
        }
        return {"ok": True, "proposal": proposal, "note": "Shown to the student as a card."}
