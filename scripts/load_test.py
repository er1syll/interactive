"""Load check: N students run the pendulum twin at the same time (MVP Step 9).

Adds N throwaway students to the demo group (only on a ``twinlab_e2e*`` database),
then each of them, concurrently: logs in, starts (or resumes) their Lab 1 session,
opens the WebSocket, runs the twin for --seconds and stops. Prints, per run and in
total: frames per second, gaps between frames (p50/p95/max), the measured period
against the exact one and, with --server-pid, the API process's CPU and memory.

Run it from backend/ against an API started by scripts/e2e_server.py:

    E2E_API_PORT=8021 E2E_DATABASE_URL=$DB uv run python ../scripts/e2e_server.py
    E2E_DATABASE_URL=$DB uv run python ../scripts/load_test.py --api http://localhost:8021 \\
        --n 20 --server-pid $(lsof -ti tcp:8021 -sTCP:LISTEN)

with DB=postgresql+asyncpg://twinlab:twinlab@localhost:5433/twinlab_e2e_load.
"""

from __future__ import annotations

import argparse
import asyncio
import itertools
import json
import os
import statistics
import sys
import time
from dataclasses import asdict, dataclass
from pathlib import Path

import httpx
from twinlab_engine.models.pendulum import exact_period
from websockets.asyncio.client import connect

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
DATABASE_URL = os.environ.get(
    "E2E_DATABASE_URL", "postgresql+asyncpg://twinlab:twinlab@localhost:5433/twinlab_e2e"
)
PASSWORD = os.environ.get("E2E_PASSWORD", "e2e-demo-password")
GROUP = "VT-22-1"

os.environ["DATABASE_URL"] = DATABASE_URL  # wins over backend/.env
sys.path.insert(0, str(BACKEND_DIR))


async def create_students(n: int) -> list[str]:
    """``load01@example.test`` … in the demo group (kept between runs)."""
    from sqlalchemy import select

    from app.core.db import SessionLocal, engine
    from app.core.security import hash_password
    from app.models import Group, GroupMember, User
    from app.models.enums import Role

    emails = [f"load{i:02d}@example.test" for i in range(1, n + 1)]
    async with SessionLocal() as db:
        group = await db.scalar(select(Group).where(Group.name == GROUP))
        if group is None:
            sys.exit(f"No group {GROUP}: is this a seeded database?")
        existing = set(await db.scalars(select(User.email).where(User.email.in_(emails))))
        password_hash = hash_password(PASSWORD)
        for i, email in enumerate(emails, start=1):
            if email in existing:
                continue
            user = User(
                email=email,
                full_name=f"Нагрузка {i:02d}",
                role=Role.STUDENT,
                password_hash=password_hash,
            )
            db.add(user)
            await db.flush()
            db.add(GroupMember(group_id=group.id, user_id=user.id))
        await db.commit()
    await engine.dispose()
    return emails


@dataclass
class RunStats:
    email: str
    frames: int
    wall_s: float
    fps: float
    gap_p50_ms: float
    gap_p95_ms: float
    gap_max_ms: float
    sim_s: float
    period_s: float | None
    period_error_pct: float | None


def percentile(values: list[float], q: float) -> float:
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, round(q * (len(ordered) - 1)))] if ordered else 0.0


async def one_run(api: str, email: str, seconds: float) -> RunStats:
    async with httpx.AsyncClient(base_url=api, timeout=30) as http:
        login = await http.post("/api/auth/login", json={"email": email, "password": PASSWORD})
        login.raise_for_status()
        token = login.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}
        assignment = (await http.get("/api/assignments", headers=headers)).json()[0]
        response = await http.post(f"/api/assignments/{assignment['id']}/sessions", headers=headers)
        response.raise_for_status()
        session = response.json()
    params = session["variant"]["params"]

    url = api.replace("http", "ws", 1) + f"/ws/sessions/{session['id']}"
    arrivals: list[float] = []
    async with connect(url, max_queue=None) as ws:
        await ws.send(json.dumps({"type": "auth", "token": token}))
        hello = json.loads(await ws.recv())
        if hello["type"] != "hello" or not hello["can_control"]:
            raise RuntimeError(f"{email}: not accepted: {hello}")
        if hello["run"]:
            await ws.send(json.dumps({"type": "run.stop"}))
        await ws.send(json.dumps({"type": "run.start"}))
        stop_sent = False
        while True:
            message = json.loads(await asyncio.wait_for(ws.recv(), 15))
            now = time.monotonic()
            if message["type"] == "frames":
                arrivals.append(now)
                if not stop_sent and now - arrivals[0] >= seconds:
                    await ws.send(json.dumps({"type": "run.stop"}))
                    stop_sent = True
            elif message["type"] == "run.summary" and stop_sent:
                summary = message
                break
            elif message["type"] == "error":
                raise RuntimeError(f"{email}: {message}")

    gaps = [1000 * (b - a) for a, b in itertools.pairwise(arrivals)]
    wall = arrivals[-1] - arrivals[0]
    period = summary["metrics"].get("period_s")
    exact = exact_period(params["L"], params["g"], params["theta0"])
    return RunStats(
        email=email,
        frames=len(arrivals),
        wall_s=round(wall, 2),
        fps=round((len(arrivals) - 1) / wall, 2) if wall > 0 else 0.0,
        gap_p50_ms=round(percentile(gaps, 0.5), 1),
        gap_p95_ms=round(percentile(gaps, 0.95), 1),
        gap_max_ms=round(max(gaps, default=0.0), 1),
        sim_s=round(summary["t"], 2),
        period_s=period,
        period_error_pct=round(100 * (period - exact) / exact, 5) if period else None,
    )


async def sample_process(pid: int, samples: list[tuple[float, float]], stop: asyncio.Event) -> None:
    """(CPU %, RSS MiB) of the server once a second, from ``ps``."""
    while not stop.is_set():
        ps = await asyncio.create_subprocess_exec(
            "ps", "-o", "%cpu=,rss=", "-p", str(pid), stdout=asyncio.subprocess.PIPE
        )
        out = (await ps.communicate())[0].decode().split()
        if len(out) == 2:
            samples.append((float(out[0]), int(out[1]) / 1024))
        try:
            await asyncio.wait_for(stop.wait(), 1.0)
        except TimeoutError:
            pass


async def main(args: argparse.Namespace) -> dict[str, object]:
    if not DATABASE_URL.rsplit("/", 1)[-1].startswith("twinlab_e2e"):
        sys.exit("refusing to add load-test users to a database not named twinlab_e2e*")
    emails = await create_students(args.n)
    print(f"{args.n} concurrent runs of {args.seconds:.0f} s against {args.api}")

    samples: list[tuple[float, float]] = []
    stop = asyncio.Event()
    sampler = (
        asyncio.create_task(sample_process(args.server_pid, samples, stop))
        if args.server_pid
        else None
    )
    began = time.monotonic()
    results = await asyncio.gather(*(one_run(args.api, e, args.seconds) for e in emails))
    elapsed = time.monotonic() - began
    stop.set()
    if sampler:
        await sampler

    print(f"\n{'student':<22}{'fps':>7}{'p50 ms':>8}{'p95 ms':>8}{'max ms':>8}{'period err %':>14}")
    for r in results:
        error = f"{r.period_error_pct:+.4f}" if r.period_error_pct is not None else "—"
        print(
            f"{r.email:<22}{r.fps:>7.1f}{r.gap_p50_ms:>8.1f}{r.gap_p95_ms:>8.1f}"
            f"{r.gap_max_ms:>8.1f}{error:>14}"
        )
    fps = [r.fps for r in results]
    total = {
        "runs": len(results),
        "seconds": args.seconds,
        "wall_s": round(elapsed, 1),
        "fps_mean": round(statistics.mean(fps), 2),
        "fps_min": min(fps),
        "frames_per_s_total": round(sum(r.frames for r in results) / elapsed, 1),
        "gap_p95_ms_worst": max(r.gap_p95_ms for r in results),
        "gap_max_ms_worst": max(r.gap_max_ms for r in results),
        "period_error_pct_worst": max(abs(r.period_error_pct or 0) for r in results),
    }
    if samples:
        cpu = [c for c, _ in samples]
        total |= {
            "cpu_pct_mean": round(statistics.mean(cpu), 1),
            "cpu_pct_max": max(cpu),
            "rss_mib_max": round(max(m for _, m in samples), 1),
        }
    print("\nTotal:", json.dumps(total, ensure_ascii=False))
    return {"total": total, "runs": [asdict(r) for r in results]}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--api", default="http://localhost:8001")
    parser.add_argument("--n", type=int, default=20, help="concurrent students")
    parser.add_argument("--seconds", type=float, default=20.0, help="wall time of each run")
    parser.add_argument("--server-pid", type=int, help="API process to sample CPU/memory of")
    parser.add_argument("--json", help="also write the results to this file")
    args = parser.parse_args()
    report = asyncio.run(main(args))
    if args.json:
        Path(args.json).write_text(json.dumps(report, indent=2), encoding="utf-8")
