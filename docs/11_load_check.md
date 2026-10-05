# 11. Load check (MVP Step 9)

First performance numbers of the live twin stream, for Chapter 4 of the thesis. The question:
can one API process serve a whole group running Lab 1 at the same time, and does the stream
stay smooth?

## Method

- `scripts/load_test.py` adds N throwaway students to the demo group (only on a
  `twinlab_e2e*` database), then all of them **at once** log in, start their Lab 1 session,
  open the WebSocket, run the pendulum for 20 s of wall time and stop.
- The client records when each `frames` message arrives. Per run: frames per second, gaps
  between frames (p50 / p95 / max) and the measured period against the exact formula.
- The API process is sampled once a second with `ps` (CPU % of one core, resident memory).
- Server: one uvicorn process started by `scripts/e2e_server.py` (in-process engine,
  `ENGINE_TIME_SCALE=1`, 30 frames/s, telemetry written to TimescaleDB), PostgreSQL in Docker.
  Client and server on the same machine: Apple M4 (10 cores), 16 GB RAM, macOS 15.5.

Reproduce (from `backend/`, database running):

```bash
export E2E_DATABASE_URL=postgresql+asyncpg://twinlab:twinlab@localhost:5433/twinlab_e2e_load
E2E_API_PORT=8021 uv run python ../scripts/e2e_server.py
```
```bash
uv run python ../scripts/load_test.py --api http://localhost:8021 --n 20 --seconds 20 --server-pid $(lsof -ti tcp:8021 -sTCP:LISTEN) --json ../docs/data/load_20.json
```

## Results

| Concurrent runs | Frames/s per run (mean / min) | Frames/s total | Frame gap p95, worst run | Frame gap max | Period error, worst | API CPU (mean / max) | API memory (max) |
|---|---|---|---|---|---|---|---|
| 20 | 30.34 / 30.33 | 580 | 36.0 ms | 86 ms | < 0.00001 % | 37 % / 58 % | 376 MiB |
| 50 | 30.34 / 30.26 | 1397 | 36.8 ms | 98.5 ms | < 0.00001 % | 54 % / 70 % | 400 MiB |

Raw data: [data/load_20.json](data/load_20.json), [data/load_50.json](data/load_50.json).

- **Frame rate holds.** Every run kept its 30 frames/s (the target is 30.3 with the frame
  period rounded to whole solver steps), with 20 and with 50 students.
- **Smooth stream.** 95 % of frame gaps stay within 36–37 ms of the ideal 33 ms. The rare
  maximum (~90 ms) is a single late frame; the browser's playback buffer (70 ms) hides it.
- **Physics unaffected.** Load changes when frames are *sent*, not the simulation: the
  measured period matches the exact formula to better than 10⁻⁵ %.
- **Headroom.** 50 parallel runs use about half of one CPU core. Python runs the event loop
  on one core, so one process should take roughly 80–100 runs before frames fall behind;
  past that, the plan is a separate engine process (docs/10_mvp_plan.md §7).

## Found and fixed: memory spike on mass login

The first 20-student run took the API process to **1 034 MiB**. The memory did not grow on
later runs (934 → 919 → 912 MiB), so it was not a leak: it was a peak that the allocator kept.
The cause was the login, not the twin: an argon2 password check takes 64 MiB, and 20
students logging in at the same second ran 20 checks in parallel in the thread pool.

Fix: at most 4 password checks run at once (`MAX_CONCURRENT_HASHES` in
`backend/app/core/security.py`); others wait a few tens of milliseconds. Peak memory for the
same test dropped to **376 MiB**. That matters for a small VPS, where the start of a lab
(a whole group signing in) is exactly when this happens.
