"""Real-time run loop for one twin run (docs/03_architecture.md §5.2).

Every frame (about 30 per second) the loop applies pending parameter changes,
integrates the model for one frame's worth of physics steps, and hands the
outputs to ``on_frame``. Pacing is drift-corrected against a monotonic clock, so
simulation time follows wall time (times ``time_scale``). If the loop falls more
than a second behind (a slow consumer, a paused laptop) it drops the backlog
instead of racing to catch up.

Metrics are computed at the end from an internal history sampled every
``history_dt`` simulation seconds, independent of the frame rate.
"""

from __future__ import annotations

import asyncio
import math
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from enum import StrEnum

import numpy as np

from .base import Params, RunData, State, TwinModel
from .solver import rk4_step

_NO_INPUTS: dict[str, float] = {}
MAX_LAG_S = 1.0


@dataclass(frozen=True)
class Frame:
    t: float
    """Simulation time, seconds since the run started."""
    values: dict[str, float]


class RunStatus(StrEnum):
    CREATED = "created"
    RUNNING = "running"
    PAUSED = "paused"
    STOPPED = "stopped"
    FAILED = "failed"


@dataclass(frozen=True)
class RunResult:
    status: RunStatus
    t: float
    metrics: dict[str, float | None]
    error: str | None = None


@dataclass
class _History:
    t: list[float] = field(default_factory=list)
    signals: dict[str, list[float]] = field(default_factory=dict)

    def add(self, t: float, values: dict[str, float]) -> None:
        self.t.append(t)
        for name, value in values.items():
            self.signals.setdefault(name, []).append(value)

    def as_run_data(self) -> RunData:
        return RunData(
            t=np.asarray(self.t, dtype=float),
            signals={k: np.asarray(v, dtype=float) for k, v in self.signals.items()},
        )


class RunLoop:
    def __init__(
        self,
        model: TwinModel,
        params: Params,
        *,
        on_frame: Callable[[Frame], Awaitable[None]],
        frame_rate: float = 30.0,
        time_scale: float = 1.0,
        max_sim_time: float | None = None,
        history_dt: float = 0.01,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        if frame_rate <= 0 or time_scale <= 0:
            raise ValueError("frame_rate and time_scale must be positive")
        self.model = model
        self.params: dict[str, float] = model.validate_params(params)
        self._on_frame = on_frame
        self._dt = model.dt
        self._steps_per_frame = max(1, round(time_scale / (frame_rate * self._dt)))
        # Wall period that makes simulation time advance exactly time_scale × wall time.
        self.frame_period = self._steps_per_frame * self._dt / time_scale
        self._history_every = max(1, round(history_dt / self._dt))
        self._max_sim_time = max_sim_time
        self._clock = clock
        self._sleep = sleep

        self._steps = 0
        self._pending: dict[str, float] = {}
        self._stop = False
        self._resumed = asyncio.Event()
        self._resumed.set()
        self.status = RunStatus.CREATED
        self._history = _History()

    # --- control (called from the same event loop) -------------------------------

    @property
    def t(self) -> float:
        return self._steps * self._dt

    @property
    def frame_rate(self) -> float:
        return 1.0 / self.frame_period

    def set_params(self, updates: Params) -> None:
        """Queue parameter changes for the next frame; raises ValueError if invalid."""
        self.model.validate_params({**self.params, **self._pending, **updates})
        self._pending.update({k: float(v) for k, v in updates.items()})

    def pause(self) -> None:
        """Pause now, or right after the first frame if the loop hasn't started yet."""
        if self.status in (RunStatus.CREATED, RunStatus.RUNNING):
            self.status = RunStatus.PAUSED
            self._resumed.clear()

    def resume(self) -> None:
        if self.status is RunStatus.PAUSED:
            self.status = RunStatus.RUNNING
            self._resumed.set()

    def stop(self) -> None:
        self._stop = True
        self._resumed.set()

    # --- the loop ---------------------------------------------------------------

    async def run(self) -> RunResult:
        if self.status is RunStatus.CREATED:
            self.status = RunStatus.RUNNING
        error = None
        try:
            await self._loop()
            self.status = RunStatus.STOPPED
        except asyncio.CancelledError:
            self.status = RunStatus.STOPPED
            raise
        except Exception as exc:  # the run fails, the server keeps going
            self.status = RunStatus.FAILED
            error = f"{type(exc).__name__}: {exc}"
        return RunResult(status=self.status, t=self.t, metrics=self._metrics(), error=error)

    async def _loop(self) -> None:
        x = self.model.initial_state(self.params)
        self._history.add(0.0, self._outputs(0.0, x))
        await self._emit(0.0, x)
        deadline = self._clock()

        while not self._stop:
            if self.status is RunStatus.PAUSED:
                await self._resumed.wait()
                deadline = self._clock()  # paused time doesn't count
                continue
            if self._pending:
                self.params = {**self.params, **self._pending}
                self._pending.clear()

            x = self._advance(x)
            await self._emit(self.t, x)
            if self._max_sim_time is not None and self.t >= self._max_sim_time:
                break

            deadline += self.frame_period
            delay = deadline - self._clock()
            if delay < -MAX_LAG_S:
                deadline = self._clock()  # too far behind: drop the backlog
                delay = 0.0
            await self._sleep(max(delay, 0.0))

    def _advance(self, x: State) -> State:
        for _ in range(self._steps_per_frame):
            x = rk4_step(self.model.derivatives, self.t, x, _NO_INPUTS, self.params, self._dt)
            self._steps += 1
            if self._steps % self._history_every == 0:
                self._history.add(self.t, self._outputs(self.t, x))
        if not np.all(np.isfinite(x)):
            raise FloatingPointError("the simulation diverged (state is not finite)")
        return x

    def _outputs(self, t: float, x: State) -> dict[str, float]:
        return self.model.outputs(t, x, _NO_INPUTS, self.params)

    async def _emit(self, t: float, x: State) -> None:
        await self._on_frame(Frame(t=t, values=self._outputs(t, x)))

    def _metrics(self) -> dict[str, float | None]:
        if len(self._history.t) < 3:
            return {}
        try:
            metrics = self.model.metrics(self._history.as_run_data(), self.params)
        except Exception:
            return {}
        return {k: (v if v is None or math.isfinite(v) else None) for k, v in metrics.items()}
