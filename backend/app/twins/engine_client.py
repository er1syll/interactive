"""The seam between the API and the twin engine.

The MVP runs simulations inside the API process (``InProcessEngine``). Later a
``RedisEngineClient`` can drive a separate engine process with the same methods,
without changing the WebSocket code (docs/10_mvp_plan.md §2).
"""

from __future__ import annotations

import asyncio
import logging
import uuid
from abc import ABC, abstractmethod
from collections.abc import Awaitable, Callable

from twinlab_engine import TwinModel
from twinlab_engine.runner import Frame, RunLoop, RunResult

log = logging.getLogger("twinlab.engine")

OnFrame = Callable[[Frame], Awaitable[None]]
OnFinish = Callable[[RunResult], Awaitable[None]]


class EngineClient(ABC):
    frame_rate: float

    @abstractmethod
    async def start(
        self,
        run_id: uuid.UUID,
        model_cls: type[TwinModel],
        params: dict[str, float],
        *,
        on_frame: OnFrame,
        on_finish: OnFinish,
    ) -> None:
        """Start a run. ``on_finish`` is called exactly once when it ends, however it ends."""

    @abstractmethod
    def set_params(self, run_id: uuid.UUID, updates: dict[str, float]) -> None: ...

    @abstractmethod
    def pause(self, run_id: uuid.UUID) -> None: ...

    @abstractmethod
    def resume(self, run_id: uuid.UUID) -> None: ...

    @abstractmethod
    def sim_time(self, run_id: uuid.UUID) -> float: ...

    @abstractmethod
    async def stop(self, run_id: uuid.UUID) -> None:
        """Stop a run and wait until its ``on_finish`` has completed."""

    @abstractmethod
    async def shutdown(self) -> None:
        """Stop every run (server shutdown)."""


class InProcessEngine(EngineClient):
    def __init__(self, *, frame_rate: float, time_scale: float, max_sim_time: float) -> None:
        self._frame_rate = frame_rate
        self._time_scale = time_scale
        self._max_sim_time = max_sim_time
        self.frame_rate = frame_rate
        self._runs: dict[uuid.UUID, tuple[RunLoop, asyncio.Task[None]]] = {}

    async def start(
        self,
        run_id: uuid.UUID,
        model_cls: type[TwinModel],
        params: dict[str, float],
        *,
        on_frame: OnFrame,
        on_finish: OnFinish,
    ) -> None:
        loop = RunLoop(
            model_cls(),
            params,
            on_frame=on_frame,
            frame_rate=self._frame_rate,
            time_scale=self._time_scale,
            max_sim_time=self._max_sim_time,
        )
        self.frame_rate = loop.frame_rate

        async def run_and_finish() -> None:
            result = await loop.run()
            self._runs.pop(run_id, None)
            try:
                await on_finish(result)
            except Exception:
                log.exception("finishing run %s failed", run_id)

        task = asyncio.create_task(run_and_finish(), name=f"twin-run-{run_id}")
        self._runs[run_id] = (loop, task)

    def _loop(self, run_id: uuid.UUID) -> RunLoop:
        return self._runs[run_id][0]

    def set_params(self, run_id: uuid.UUID, updates: dict[str, float]) -> None:
        self._loop(run_id).set_params(updates)

    def pause(self, run_id: uuid.UUID) -> None:
        self._loop(run_id).pause()

    def resume(self, run_id: uuid.UUID) -> None:
        self._loop(run_id).resume()

    def sim_time(self, run_id: uuid.UUID) -> float:
        return self._loop(run_id).t

    async def stop(self, run_id: uuid.UUID) -> None:
        entry = self._runs.get(run_id)
        if entry is None:
            return
        loop, task = entry
        loop.stop()
        await task

    async def shutdown(self) -> None:
        for run_id in list(self._runs):
            await self.stop(run_id)
