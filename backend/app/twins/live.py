"""Live twin runs of lab sessions, shared by every connected tab.

One ``SessionHub`` per lab session holds its active run (at most one) and the
WebSocket subscribers: the student's tab(s) and any teacher watching. Frames from
the engine go to every subscriber and to the telemetry recorder; every control
action is checked, applied, logged in ``control_events`` and announced to all.

If the student's last tab disconnects, the run pauses; if nobody comes back
within the grace period, it stops (docs/03_architecture.md §5.3).
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
import uuid
from collections import deque
from collections.abc import Callable, Coroutine
from dataclasses import dataclass, field
from datetime import UTC, datetime
from functools import partial
from typing import Any

from pydantic import ValidationError
from sqlalchemy import update
from twinlab_engine import TwinModel
from twinlab_engine.runner import Frame, RunResult
from twinlab_engine.runner import RunStatus as EngineStatus

from app.core.config import Settings
from app.core.db import SessionLocal
from app.models import ControlEvent, TwinRun
from app.models.enums import ActorType, ControlKind, RunStatus, SessionStatus
from app.sessions.protocol import (
    ControlMessage,
    PauseMessage,
    PingMessage,
    ResetMessage,
    ResumeMessage,
    StartMessage,
    StopMessage,
    client_message,
)

from .controls import ControlError, live_changes, start_params
from .engine_client import EngineClient
from .recorder import TelemetryRecorder

log = logging.getLogger("twinlab.live")

QUEUE_SIZE = 120
"""Messages buffered per connection (about 4 s of frames)."""
CONTROL_MESSAGES_PER_S = 20


@dataclass(frozen=True)
class Actor:
    type: ActorType
    id: uuid.UUID | None


SYSTEM = Actor(ActorType.SYSTEM, None)


@dataclass(eq=False)
class Subscriber:
    """One WebSocket connection: an outgoing queue drained by the socket's sender task."""

    actor: Actor
    is_owner: bool
    can_control: bool
    queue: asyncio.Queue[dict[str, Any]] = field(default_factory=lambda: asyncio.Queue(QUEUE_SIZE))
    _recent: deque[float] = field(default_factory=deque)

    def send(self, message: dict[str, Any], *, droppable: bool = False) -> None:
        try:
            self.queue.put_nowait(message)
        except asyncio.QueueFull:
            if droppable:
                return  # a slow client skips frames rather than falling behind
            self.queue.get_nowait()  # make room: control messages must arrive
            self.queue.put_nowait(message)

    def allow_control(self) -> bool:
        now = time.monotonic()
        while self._recent and self._recent[0] <= now - 1.0:
            self._recent.popleft()
        if len(self._recent) >= CONTROL_MESSAGES_PER_S:
            return False
        self._recent.append(now)
        return True


@dataclass(eq=False)
class ActiveRun:
    id: uuid.UUID
    params: dict[str, float]
    started_at: datetime
    recorder: TelemetryRecorder
    paused: bool = False
    seq: int = 0
    stop_logged: bool = False
    last_frame: dict[str, Any] | None = None
    """Latest frame, sent in ``hello`` so a reconnecting tab can draw a paused run."""


def _error(code: str, message: str, req: str | None = None) -> dict[str, Any]:
    return {"type": "error", "req": req, "code": code, "message": message}


class SessionHub:
    def __init__(
        self,
        *,
        session_id: uuid.UUID,
        model_cls: type[TwinModel],
        twin_model_id: uuid.UUID,
        variant_params: dict[str, float],
        locked: list[str],
        engine: EngineClient,
        settings: Settings,
        recorder_factory: Callable[..., TelemetryRecorder] = TelemetryRecorder,
        on_idle: Callable[[SessionHub], None],
    ) -> None:
        self.session_id = session_id
        self.model_cls = model_cls
        self.twin_model_id = twin_model_id
        self.variant_params = variant_params
        self.locked = locked
        self.engine = engine
        self.settings = settings
        self._recorder_factory = recorder_factory
        self._on_idle = on_idle
        self.subscribers: set[Subscriber] = set()
        self.run: ActiveRun | None = None
        self.closed = False
        """The session was submitted: no more control, by anyone."""
        self._lock = asyncio.Lock()
        self._timer_generation = 0
        self._timer_pending = False
        self._timer_task: asyncio.Task[None] | None = None  # strong ref: asyncio keeps weak ones

    # --- connections ---------------------------------------------------------------

    def join(self, sub: Subscriber) -> None:
        if self.closed:
            sub.can_control = False
        self.subscribers.add(sub)
        if sub.is_owner:
            self._timer_generation += 1  # cancels a pending "stop after disconnect"
            self._timer_pending = False
        sub.send(self._hello(sub))

    async def leave(self, sub: Subscriber) -> None:
        self.subscribers.discard(sub)
        if self.run is not None and not self._owner_connected():
            async with self._lock:
                if self.run is not None and not self.run.paused:
                    await self._pause(SYSTEM)
            self._schedule_stop()
        self._maybe_idle()

    def _owner_connected(self) -> bool:
        return any(s.is_owner for s in self.subscribers)

    async def close(self, status: SessionStatus) -> None:
        """The session was submitted: stop its run and make every tab read-only."""
        self.closed = True
        for sub in self.subscribers:
            sub.can_control = False
        async with self._lock:
            if self.run is not None:
                await self._finish(self.run, ControlKind.STOP, SYSTEM, {"reason": "submitted"})
        self._broadcast({"type": "session.closed", "status": status.value})
        self._maybe_idle()

    def _hello(self, sub: Subscriber) -> dict[str, Any]:
        return {
            "type": "hello",
            "session_id": str(self.session_id),
            "role": "student" if sub.is_owner else "observer",
            "can_control": sub.can_control,
            "frame_rate": round(self.engine.frame_rate, 3),
            "signals": [vars(s) for s in self.model_cls.signals],
            "params": self.variant_params,
            "locked": self.locked,
            "live": sorted(self.model_cls.live_params()),
            "run": self.run_info(),
        }

    def run_info(self) -> dict[str, Any] | None:
        """The active run as clients see it (also the tutor's live view of the twin)."""
        run = self.run
        if run is None:
            return None
        return {
            "run_id": str(run.id),
            "status": "paused" if run.paused else "running",
            "t": self._sim_time(run),
            "params": run.params,
            "frame": run.last_frame,
        }

    def _broadcast(self, message: dict[str, Any], *, droppable: bool = False) -> None:
        for sub in list(self.subscribers):
            sub.send(message, droppable=droppable)

    # --- incoming messages ---------------------------------------------------------

    async def handle(self, sub: Subscriber, text: str) -> None:
        try:
            msg = client_message.validate_python(json.loads(text))
        except (json.JSONDecodeError, ValidationError) as exc:
            sub.send(_error("bad_message", _short(exc)))
            return
        if isinstance(msg, PingMessage):
            sub.send({"type": "pong", "req": msg.req})
            return
        if not sub.can_control:
            sub.send(_error("read_only", "You can watch this session but not control it", msg.req))
            return
        if not sub.allow_control():
            sub.send(_error("too_fast", "Too many control messages, slow down", msg.req))
            return
        try:
            async with self._lock:
                if self.closed:  # submitted while this message waited for the lock
                    raise ControlError("read_only", "This session has been submitted")
                await self._apply(msg, sub.actor)
        except ControlError as exc:
            sub.send(_error(exc.code, exc.message, msg.req))
            return
        sub.send({"type": "ack", "req": msg.req})

    async def _apply(
        self,
        msg: StartMessage
        | ResetMessage
        | ControlMessage
        | PauseMessage
        | ResumeMessage
        | StopMessage,
        actor: Actor,
    ) -> None:
        match msg:
            case StartMessage(params=overrides, via=via):
                if self.run is not None:
                    raise ControlError("run_active", "A run is already going: stop or reset it")
                await self._begin(
                    start_params(self.model_cls, self.variant_params, self.locked, overrides),
                    actor,
                    via,
                )
            case ResetMessage(params=overrides, via=via):
                base = self.run.params if self.run else self.variant_params
                params = start_params(self.model_cls, base, self.locked, overrides)
                if self.run is not None:
                    await self._finish(self.run, ControlKind.RESET, actor)
                await self._begin(params, actor, via)
            case ControlMessage(params=updates, via=via):
                await self._set_params(self._require_run(), updates, actor, via)
            case PauseMessage():
                await self._pause(actor)
            case ResumeMessage():
                await self._resume(actor)
            case StopMessage():
                await self._finish(self._require_run(), ControlKind.STOP, actor)

    def _require_run(self) -> ActiveRun:
        if self.run is None:
            raise ControlError("no_active_run", "There is no run: start one first")
        return self.run

    # --- run lifecycle -----------------------------------------------------------

    async def _begin(self, params: dict[str, float], actor: Actor, via: str | None = None) -> None:
        run_id = uuid.uuid4()
        started_at = datetime.now(UTC)
        async with SessionLocal() as db:
            db.add(
                TwinRun(
                    id=run_id,
                    session_id=self.session_id,
                    twin_model_id=self.twin_model_id,
                    params=params,
                    status=RunStatus.RUNNING,
                    started_at=started_at,
                )
            )
            await db.flush()  # the run row must exist before its first event
            payload: dict[str, Any] = {"params": params} | ({"via": via} if via else {})
            db.add(self._event(run_id, ControlKind.START, actor, payload, 0.0))
            await db.commit()

        recorder = self._recorder_factory(
            run_id,
            started_at,
            [s.name for s in self.model_cls.signals],
            flush_interval=self.settings.telemetry_flush_s,
        )
        recorder.start()
        run = ActiveRun(id=run_id, params=params, started_at=started_at, recorder=recorder)
        self.run = run
        self._broadcast({"type": "run.started", "run_id": str(run_id), "params": params, "t": 0.0})
        await self.engine.start(
            run_id,
            self.model_cls,
            params,
            on_frame=partial(self._on_frame, run),
            on_finish=partial(self._on_finish, run),
        )

    async def _on_frame(self, run: ActiveRun, frame: Frame) -> None:
        run.seq += 1
        run.recorder.add(frame)
        run.last_frame = {"t": round(frame.t, 6), "v": frame.values}
        self._broadcast(
            {"type": "frames", "run_id": str(run.id), "seq": run.seq, "frames": [run.last_frame]},
            droppable=True,
        )

    async def _finish(
        self,
        run: ActiveRun,
        kind: ControlKind,
        actor: Actor,
        payload: dict[str, Any] | None = None,
    ) -> None:
        """Log why the run ends, stop it and wait until ``_on_finish`` is done."""
        await self._log(run, kind, actor, payload or {})
        run.stop_logged = True
        await self.engine.stop(run.id)

    async def _on_finish(self, run: ActiveRun, result: RunResult) -> None:
        await run.recorder.close()
        failed = result.status is EngineStatus.FAILED
        status = RunStatus.FAILED if failed else RunStatus.STOPPED
        if not run.stop_logged:  # ended by itself: time limit or an error
            await self._log(run, ControlKind.STOP, SYSTEM, {"reason": result.error or "time limit"})
        async with SessionLocal() as db:
            await db.execute(
                update(TwinRun)
                .where(TwinRun.id == run.id)
                .values(status=status, ended_at=datetime.now(UTC), metrics=result.metrics)
            )
            await db.commit()
        if self.run is run:
            self.run = None
        self._broadcast(
            {
                "type": "run.summary",
                "run_id": str(run.id),
                "status": status.value,
                "t": result.t,
                "metrics": result.metrics,
                "error": result.error,
            }
        )
        if result.error:
            log.warning("run %s failed: %s", run.id, result.error)
        self._maybe_idle()

    async def _set_params(
        self, run: ActiveRun, updates: dict[str, Any], actor: Actor, via: str | None = None
    ) -> None:
        changes = live_changes(self.model_cls, run.params, self.locked, updates)
        self.engine.set_params(run.id, changes)
        run.params = {**run.params, **changes}
        payload: dict[str, Any] = {"params": changes} | ({"via": via} if via else {})
        await self._log(run, ControlKind.SET_PARAM, actor, payload)
        self._broadcast(
            {
                "type": "run.params",
                "run_id": str(run.id),
                "params": run.params,
                "changed": changes,
                "t": self._sim_time(run),
            }
        )

    async def _pause(self, actor: Actor) -> None:
        run = self._require_run()
        if run.paused:
            return
        self.engine.pause(run.id)
        run.paused = True
        t = self._sim_time(run)
        self._broadcast_status(run, RunStatus.PAUSED, t)
        await self._save_status(run, RunStatus.PAUSED, ControlKind.PAUSE, actor, t)

    async def _resume(self, actor: Actor) -> None:
        run = self._require_run()
        if not run.paused:
            return
        t = self._sim_time(run)
        # Announce first, so clients always see "running" before the next frame.
        self._broadcast_status(run, RunStatus.RUNNING, t)
        self.engine.resume(run.id)
        run.paused = False
        await self._save_status(run, RunStatus.RUNNING, ControlKind.RESUME, actor, t)

    def _broadcast_status(self, run: ActiveRun, status: RunStatus, t: float) -> None:
        self._broadcast(
            {"type": "run.status", "run_id": str(run.id), "status": status.value, "t": t}
        )

    async def _save_status(
        self, run: ActiveRun, status: RunStatus, kind: ControlKind, actor: Actor, t: float
    ) -> None:
        async with SessionLocal() as db:
            await db.execute(update(TwinRun).where(TwinRun.id == run.id).values(status=status))
            db.add(self._event(run.id, kind, actor, {}, t))
            await db.commit()

    # --- helpers -----------------------------------------------------------------

    def _sim_time(self, run: ActiveRun) -> float:
        try:
            return round(self.engine.sim_time(run.id), 6)
        except KeyError:  # already finished
            return 0.0

    def _event(
        self,
        run_id: uuid.UUID,
        kind: ControlKind,
        actor: Actor,
        payload: dict[str, Any],
        sim_time: float,
    ) -> ControlEvent:
        return ControlEvent(
            run_id=run_id,
            actor_type=actor.type,
            actor_id=actor.id,
            kind=kind,
            payload=payload,
            sim_time=sim_time,
        )

    async def _log(
        self, run: ActiveRun, kind: ControlKind, actor: Actor, payload: dict[str, Any]
    ) -> None:
        async with SessionLocal() as db:
            db.add(self._event(run.id, kind, actor, payload, self._sim_time(run)))
            await db.commit()

    def _schedule_stop(self) -> None:
        self._timer_generation += 1
        self._timer_pending = True
        self._timer_task = asyncio.create_task(
            self._stop_after_grace(self._timer_generation), name=f"grace-{self.session_id}"
        )

    async def _stop_after_grace(self, generation: int) -> None:
        await asyncio.sleep(self.settings.ws_disconnect_grace_s)
        if generation != self._timer_generation:
            return  # the student came back (or a newer timer took over)
        self._timer_pending = False
        async with self._lock:
            if self.run is not None and not self._owner_connected():
                await self._finish(self.run, ControlKind.STOP, SYSTEM)
        self._maybe_idle()

    def _maybe_idle(self) -> None:
        if not self.subscribers and self.run is None and not self._timer_pending:
            self._on_idle(self)


def _short(exc: Exception) -> str:
    if isinstance(exc, ValidationError):
        first = exc.errors()[0]
        where = ".".join(str(p) for p in first["loc"])
        return f"{where}: {first['msg']}" if where else first["msg"]
    return "message is not valid JSON"


class LiveRegistry:
    """All hubs of this process (one per lab session with a connection or a run)."""

    def __init__(self, engine: EngineClient, settings: Settings) -> None:
        self.engine = engine
        self.settings = settings
        self.hubs: dict[uuid.UUID, SessionHub] = {}
        self._background: set[asyncio.Task[Any]] = set()

    def spawn(self, coro: Coroutine[Any, Any, Any], name: str) -> asyncio.Task[Any]:
        """Run work that must finish even if the caller is cancelled (kept referenced)."""
        task = asyncio.create_task(coro, name=name)
        self._background.add(task)
        task.add_done_callback(self._background.discard)
        return task

    def hub(self, session_id: uuid.UUID, factory: Callable[[], SessionHub]) -> SessionHub:
        hub = self.hubs.get(session_id)
        if hub is None:
            hub = self.hubs[session_id] = factory()
        return hub

    def drop(self, hub: SessionHub) -> None:
        if self.hubs.get(hub.session_id) is hub:
            del self.hubs[hub.session_id]

    async def close_session(self, session_id: uuid.UUID, status: SessionStatus) -> None:
        """A session was submitted: stop its run, tell its tabs (if it has a hub)."""
        hub = self.hubs.get(session_id)
        if hub is not None:
            await hub.close(status)

    @property
    def active_runs(self) -> int:
        return sum(1 for hub in self.hubs.values() if hub.run is not None)

    async def shutdown(self) -> None:
        if self._background:
            await asyncio.gather(*self._background, return_exceptions=True)
        await self.engine.shutdown()  # each run's on_finish saves it
        self.hubs.clear()
