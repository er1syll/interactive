"""Buffers a run's frames and writes them to the telemetry hypertable in batches.

One COPY per second instead of one INSERT per sample: at 30 frames/s and five
signals that is 150 rows per second per run.
"""

from __future__ import annotations

import asyncio
import logging
import uuid
from collections.abc import Sequence
from datetime import datetime, timedelta

from twinlab_engine.runner import Frame

from app.core.db import engine
from app.models.enums import TelemetrySource

log = logging.getLogger("twinlab.recorder")

COLUMNS = ("time", "run_id", "source", "signal", "value")
Row = tuple[datetime, uuid.UUID, str, str, float]


async def copy_rows(rows: Sequence[Row]) -> None:
    async with engine.connect() as conn:
        raw = await conn.get_raw_connection()
        # asyncpg's COPY: the fastest bulk insert PostgreSQL offers.
        await raw.driver_connection.copy_records_to_table(  # type: ignore[union-attr]
            "telemetry", records=rows, columns=list(COLUMNS)
        )


class TelemetryRecorder:
    def __init__(
        self,
        run_id: uuid.UUID,
        started_at: datetime,
        signals: Sequence[str],
        *,
        flush_interval: float = 1.0,
    ) -> None:
        self.run_id = run_id
        self.started_at = started_at
        self.signals = tuple(signals)
        self.flush_interval = flush_interval
        self.rows_written = 0
        self._rows: list[Row] = []
        self._task: asyncio.Task[None] | None = None
        self._lock = asyncio.Lock()

    def start(self) -> None:
        self._task = asyncio.create_task(self._flush_periodically(), name=f"rec-{self.run_id}")

    def add(self, frame: Frame) -> None:
        time = self.started_at + timedelta(seconds=frame.t)
        source = TelemetrySource.SIM.value
        self._rows.extend(
            (time, self.run_id, source, name, float(frame.values[name]))
            for name in self.signals
            if name in frame.values
        )

    async def flush(self) -> None:
        async with self._lock:
            rows, self._rows = self._rows, []
            if not rows:
                return
            try:
                await copy_rows(rows)
                self.rows_written += len(rows)
            except Exception:
                log.exception("writing %d telemetry rows of run %s failed", len(rows), self.run_id)

    async def _flush_periodically(self) -> None:
        while True:
            await asyncio.sleep(self.flush_interval)
            await self.flush()

    async def close(self) -> None:
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        await self.flush()
