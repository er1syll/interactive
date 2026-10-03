"""Drive a live twin run from the terminal, before any UI exists (MVP Step 5).

Run it from backend/ so it uses the backend's environment:

    uv run python ../scripts/ws_client.py --seconds 10 --damping 0.05

It logs in as a demo student, starts (or resumes) their Lab 1 session, opens the
WebSocket, starts a run, optionally changes the damping halfway, stops, and
prints the frame rate, the run's measured period and the expected period.
The demo password comes from SEED_PASSWORD or backend/.env.seed.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import time
from pathlib import Path

import httpx
from twinlab_engine.models.pendulum import exact_period
from websockets.asyncio.client import connect

SEED_FILE = Path(__file__).resolve().parents[1] / "backend" / ".env.seed"


def demo_password() -> str:
    if os.environ.get("SEED_PASSWORD"):
        return os.environ["SEED_PASSWORD"]
    for line in SEED_FILE.read_text(encoding="utf-8").splitlines() if SEED_FILE.exists() else []:
        if line.startswith("SEED_PASSWORD="):
            return line.split("=", 1)[1].strip()
    sys.exit("No demo password: set SEED_PASSWORD or run the seed first (scripts/dev.sh).")


async def open_session(api: str, email: str) -> tuple[str, dict]:
    async with httpx.AsyncClient(base_url=api, timeout=10) as http:
        login = await http.post(
            "/api/auth/login", json={"email": email, "password": demo_password()}
        )
        login.raise_for_status()
        token = login.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}
        assignment = (await http.get("/api/assignments", headers=headers)).json()[0]
        session = await http.post(f"/api/assignments/{assignment['id']}/sessions", headers=headers)
        session.raise_for_status()
        return token, session.json()


async def main(args: argparse.Namespace) -> None:
    token, session = await open_session(args.api, args.email)
    params = session["variant"]["params"]
    print(f"Session {session['id']} (attempt {session['attempt_no']}) for {args.email}")
    print(f"Variant: L={params['L']} m, theta0={params['theta0']} deg, b={params['b']}")

    url = args.api.replace("http", "ws", 1) + f"/ws/sessions/{session['id']}"
    async with connect(url) as ws:
        await ws.send(json.dumps({"type": "auth", "token": token}))
        hello = json.loads(await ws.recv())
        if hello["type"] != "hello":
            sys.exit(f"Not accepted: {hello}")
        if hello["run"]:  # a run left over from before: stop it first
            await ws.send(json.dumps({"type": "run.stop"}))
        await ws.send(json.dumps({"type": "run.start", "req": "start"}))

        frames = 0
        started = None
        last_print = 0.0
        damping_sent = stop_sent = False
        while True:
            message = json.loads(await asyncio.wait_for(ws.recv(), 10))
            kind = message["type"]
            now = time.monotonic()
            if kind == "error":
                print(f"! {message['code']}: {message['message']}")
            elif kind == "run.params":
                print(f"  damping changed: {message['changed']} at t={message['t']:.2f} s")
            elif kind == "frames":
                frames += 1
                started = started or now
                frame = message["frames"][0]
                if now - last_print >= 1.0:
                    rate = (frames - 1) / (now - started) if now > started else 0.0
                    v = frame["v"]
                    print(
                        f"  t={frame['t']:6.2f} s  theta={v['theta']:+.4f} rad  "
                        f"E={v['E']:.4f} J  {rate:5.1f} frames/s"
                    )
                    last_print = now
                elapsed = now - started
                if args.damping is not None and not damping_sent and elapsed > args.seconds / 2:
                    await ws.send(
                        json.dumps({"type": "control.set", "params": {"b": args.damping}})
                    )
                    damping_sent = True
                if not stop_sent and elapsed >= args.seconds:
                    await ws.send(json.dumps({"type": "run.stop", "req": "stop"}))
                    stop_sent = True
            elif kind == "run.summary" and stop_sent:
                wall = time.monotonic() - started
                print(
                    f"\nRun {message['run_id']} {message['status']}: "
                    f"{frames} frames in {wall:.2f} s = {frames / wall:.1f} frames/s, "
                    f"simulated {message['t']:.2f} s"
                )
                for name, value in message["metrics"].items():
                    print(f"  {name:<18} {value}")
                expected = exact_period(params["L"], params["g"], params["theta0"])
                measured = message["metrics"].get("period_s")
                if measured:
                    error = 100 * (measured - expected) / expected
                    print(f"  expected period    {expected:.6f} s  (difference {error:+.4f} %)")
                return


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--api", default="http://localhost:8000")
    parser.add_argument("--email", default="student1@example.com")
    parser.add_argument("--seconds", type=float, default=10.0, help="wall time to run")
    parser.add_argument("--damping", type=float, help="change b to this value halfway")
    asyncio.run(main(parser.parse_args()))
