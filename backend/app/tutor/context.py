"""What the tutor knows: the lab (stable per session) and the twin right now (per question).

Nothing here may contain expected answers: tasks go in as prompts only. No names,
emails or ids of people go to the LLM (docs/06_ai_modules.md §1, "minimum data out").
"""

from __future__ import annotations

import json
import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from twinlab_engine import TwinModel

from app.labs.access import AssignmentContext
from app.models import ControlEvent, TwinRun
from app.models.enums import RunStatus
from app.twins.live import LiveRegistry

MAX_TWIN_DESCRIPTION = 2000
RECENT_EVENTS = 5


def lab_context(
    ctx: AssignmentContext,
    model_cls: type[TwinModel],
    variant_params: dict[str, float],
    locked: list[str],
) -> str:
    props = model_cls.param_schema["properties"]
    live = model_cls.live_params()
    params = []
    for name, spec in props.items():
        notes = []
        if name in locked:
            notes.append("locked by the student's variant")
        elif name in live:
            notes.append("live: changes apply during a run")
        else:
            notes.append("applies after Reset or on the next Start")
        if "enum" in spec:
            limits = "one of " + ", ".join(str(v) for v in spec["enum"])
        else:
            limits = f"{spec.get('minimum')}…{spec.get('maximum')}"
        params.append(
            f"- {name}: {spec.get('title', name)}, {spec.get('unit', '')}, {limits}; "
            f"variant value {variant_params.get(name)}; {'; '.join(notes)}"
        )
    signals = ", ".join(f"{s.name} ({s.unit}): {s.label}" for s in model_cls.signals)
    tasks = "\n".join(
        f"{task.order_index}. [{task.type.value}, {task.points:g} points] {task.prompt_md}"
        for task in sorted(ctx.lab.tasks, key=lambda t: t.order_index)
    )
    description = (ctx.twin.description_md or "")[:MAX_TWIN_DESCRIPTION]
    return f"""<lab_context>
Course: {ctx.course.title}
Course language: {ctx.course.language.value}
Lab: {ctx.lab.title}
Tutor mode: {ctx.assignment.tutor_mode.value}

Objectives:
{ctx.lab.objectives_md}

Instructions:
{ctx.lab.instructions_md}

Tasks (prompts only; you are not given the expected answers):
{tasks}

Digital twin: {ctx.twin.name}
{description}

Parameters (name: title, unit, allowed values; the student's variant value; when it applies):
{chr(10).join(params)}

Signals on the live chart: {signals}
</lab_context>"""


async def twin_snapshot(
    db: AsyncSession, live: LiveRegistry, session_id: uuid.UUID
) -> dict[str, Any]:
    """The twin as the student sees it now: the live run, the last finished run, recent actions."""
    hub = live.hubs.get(session_id)
    info = hub.run_info() if hub else None
    current = None
    if info is not None:
        frame = info.get("frame") or {}
        current = {
            "status": info["status"],
            "t_s": info["t"],
            "params": info["params"],
            "values": frame.get("v"),
        }

    runs = list(
        await db.scalars(
            select(TwinRun)
            .where(TwinRun.session_id == session_id)
            .order_by(TwinRun.started_at.desc())
            .limit(20)
        )
    )
    finished = [r for r in runs if r.status in (RunStatus.STOPPED, RunStatus.FAILED)]
    last_finished = None
    if finished:
        run = finished[0]
        last_finished = {
            "status": run.status.value,
            "params": run.params,
            "metrics": run.metrics or {},
        }

    events: list[dict[str, Any]] = []
    if runs:
        rows = await db.scalars(
            select(ControlEvent)
            .where(ControlEvent.run_id == runs[0].id)
            .order_by(ControlEvent.id.desc())
            .limit(RECENT_EVENTS)
        )
        for event in reversed(list(rows)):
            entry: dict[str, Any] = {"action": event.kind.value, "by": event.actor_type.value}
            if event.sim_time is not None:
                entry["t_s"] = round(event.sim_time, 2)
            if event.payload.get("params"):
                entry["params"] = event.payload["params"]
            events.append(entry)

    return {
        "current_run": current,
        "finished_runs": len(finished),
        "last_finished_run": last_finished,
        "recent_actions": events,
    }


def render_snapshot(snapshot: dict[str, Any]) -> str:
    return (
        "<twin_snapshot>\n"
        "Server data about the student's twin at the moment of the question "
        "(t_s = simulation time in seconds, values in the signal units):\n"
        f"{json.dumps(snapshot, ensure_ascii=False)}\n"
        "</twin_snapshot>"
    )
