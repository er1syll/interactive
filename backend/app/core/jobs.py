"""Background jobs inside the API process (document ingestion).

The design moves these to an ``ai-worker`` with a Redis queue (docs/03); in the
single-process MVP they are asyncio tasks, kept referenced until they finish.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Coroutine
from typing import Any

log = logging.getLogger("twinlab.jobs")


class BackgroundJobs:
    def __init__(self) -> None:
        self._tasks: set[asyncio.Task[Any]] = set()

    def spawn(self, coro: Coroutine[Any, Any, Any], name: str) -> asyncio.Task[Any]:
        task = asyncio.create_task(coro, name=name)
        self._tasks.add(task)
        task.add_done_callback(self._done)
        return task

    def _done(self, task: asyncio.Task[Any]) -> None:
        self._tasks.discard(task)
        if not task.cancelled() and task.exception() is not None:
            log.error("job %s failed", task.get_name(), exc_info=task.exception())

    @property
    def running(self) -> int:
        return len(self._tasks)

    async def wait(self) -> None:
        """Let running jobs finish (shutdown, tests). Callers bound it with asyncio.timeout."""
        if self._tasks:
            await asyncio.wait(set(self._tasks))
