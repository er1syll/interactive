"""The live twin stream over WebSocket, end to end against the test database.

Runs use ENGINE_TIME_SCALE=10 (conftest): frames still arrive ~30 times per
second, but each one covers 0.33 s of simulation, so a 15 s experiment takes 1.5 s.
"""

import asyncio
import itertools
import json
import time
import uuid

import pytest
from conftest import DEMO_PASSWORD, STUDENT1, STUDENT2, TEACHER
from sqlalchemy import func, select, update
from starlette.testclient import TestClient
from starlette.websockets import WebSocketDisconnect
from twinlab_engine.models.pendulum import exact_period

from app.core.db import SessionLocal
from app.main import app
from app.models import ControlEvent, LabSession, Telemetry, TwinModelRecord, TwinRun
from app.models.enums import ControlKind, RunStatus, SessionStatus

pytestmark = pytest.mark.usefixtures("clean_sync")


@pytest.fixture
def api():
    with TestClient(app) as client:  # runs startup/shutdown like a real server
        yield client


def token(api, email):
    response = api.post("/api/auth/login", json={"email": email, "password": DEMO_PASSWORD})
    assert response.status_code == 200, response.text
    return response.json()["access_token"]


def start_session(api, tok):
    headers = {"Authorization": f"Bearer {tok}"}
    assignment = api.get("/api/assignments", headers=headers).json()[0]
    response = api.post(f"/api/assignments/{assignment['id']}/sessions", headers=headers)
    assert response.status_code in (200, 201), response.text
    return response.json()


def auth(ws, tok):
    ws.send_json({"type": "auth", "token": tok})
    hello = ws.receive_json()
    assert hello["type"] == "hello", hello
    return hello


def until(ws, kind, limit=600):
    """Next message of ``kind`` and the messages that came before it."""
    before = []
    for _ in range(limit):
        message = ws.receive_json()
        if message["type"] == kind:
            return message, before
        before.append(message)
    raise AssertionError(f"no {kind!r} within {limit} messages")


def frames(ws, count):
    return [m for m in (until(ws, "frames")[0] for _ in range(count))]


def db(query_fn):
    async def go():
        async with SessionLocal() as session:
            return await query_fn(session)

    return asyncio.run(go())


def wait_for(predicate, timeout=5.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return
        time.sleep(0.05)
    raise AssertionError("condition not met in time")


@pytest.fixture
def student(api):
    tok = token(api, STUDENT1)
    return tok, start_session(api, tok)


def test_hello_describes_the_session(api, student):
    tok, session = student
    with api.websocket_connect(f"/ws/sessions/{session['id']}") as ws:
        hello = auth(ws, tok)
    assert hello["role"] == "student"
    assert hello["can_control"] is True
    assert [s["name"] for s in hello["signals"]] == ["theta", "omega", "Ek", "Ep", "E"]
    assert hello["params"] == session["variant"]["params"]
    assert hello["locked"] == ["L", "g"]
    assert hello["live"] == ["b"]
    assert hello["run"] is None
    assert hello["frame_rate"] == pytest.approx(30, abs=1)


def test_frames_arrive_about_30_times_per_second(api, student):
    tok, session = student
    with api.websocket_connect(f"/ws/sessions/{session['id']}") as ws:
        auth(ws, tok)
        ws.send_json({"type": "run.start", "req": "s1"})
        started, _ = until(ws, "run.started")
        assert until(ws, "ack")[0]["req"] == "s1"
        first = frames(ws, 1)[0]
        began = time.monotonic()
        batch = frames(ws, 30)
        elapsed = time.monotonic() - began

    assert 0.7 < elapsed < 1.6  # ~30 fps
    assert started["params"] == session["variant"]["params"]
    seqs = [first["seq"]] + [f["seq"] for f in batch]
    assert seqs == sorted(seqs)
    times = [f["frames"][0]["t"] for f in batch]
    assert all(b > a for a, b in itertools.pairwise(times))
    assert set(batch[0]["frames"][0]["v"]) == {"theta", "omega", "Ek", "Ep", "E"}


def test_stop_reports_the_period_and_saves_the_run(api, student):
    tok, session = student
    params = session["variant"]["params"]
    with api.websocket_connect(f"/ws/sessions/{session['id']}") as ws:
        auth(ws, tok)
        ws.send_json({"type": "run.start"})
        run_id = until(ws, "run.started")[0]["run_id"]
        frames(ws, 45)  # ~15 s of simulation
        ws.send_json({"type": "run.stop", "req": "x"})
        summary, before = until(ws, "run.summary")
        last_seq = max(m["seq"] for m in before if m["type"] == "frames")

    assert summary["run_id"] == run_id
    assert summary["status"] == "stopped"
    expected = exact_period(params["L"], params["g"], params["theta0"])
    assert summary["metrics"]["period_s"] == pytest.approx(expected, rel=1e-3)

    async def check(s):
        run = await s.get(TwinRun, uuid.UUID(run_id))
        theta_rows = await s.scalar(
            select(func.count())
            .select_from(Telemetry)
            .where(Telemetry.run_id == run.id, Telemetry.signal == "theta")
        )
        kinds = (
            await s.scalars(
                select(ControlEvent.kind)
                .where(ControlEvent.run_id == run.id)
                .order_by(ControlEvent.id)
            )
        ).all()
        return run, theta_rows, kinds

    run, theta_rows, kinds = db(check)
    assert run.status is RunStatus.STOPPED
    assert run.ended_at is not None
    assert run.metrics["period_s"] == summary["metrics"]["period_s"]
    assert theta_rows == last_seq  # every frame was recorded
    assert kinds == [ControlKind.START, ControlKind.STOP]

    # The recorded run is readable through the REST API from Step 4.
    telemetry = api.get(
        f"/api/runs/{run_id}/telemetry", headers={"Authorization": f"Bearer {tok}"}
    ).json()
    assert len(telemetry["signals"]["theta"]["t"]) == last_seq


def test_live_damping_change(api, student):
    tok, session = student
    with api.websocket_connect(f"/ws/sessions/{session['id']}") as ws:
        auth(ws, tok)
        ws.send_json({"type": "run.start"})
        run_id = until(ws, "run.started")[0]["run_id"]
        frames(ws, 5)
        ws.send_json({"type": "control.set", "req": "d", "params": {"b": 0.1}})
        changed, _ = until(ws, "run.params")
        assert until(ws, "ack")[0]["req"] == "d"
        frames(ws, 5)

    assert changed["changed"] == {"b": 0.1}
    assert changed["params"]["b"] == 0.1

    async def payloads(s):
        return (
            await s.scalars(
                select(ControlEvent.payload).where(
                    ControlEvent.run_id == uuid.UUID(run_id),
                    ControlEvent.kind == ControlKind.SET_PARAM,
                )
            )
        ).all()

    assert db(payloads) == [{"params": {"b": 0.1}}]


@pytest.mark.parametrize(
    ("message", "code"),
    [
        ({"type": "control.set", "params": {"L": 1.0}}, "param_locked"),
        ({"type": "control.set", "params": {"theta0": 20}}, "param_not_live"),
        ({"type": "control.set", "params": {"b": 99}}, "param_invalid"),
        ({"type": "control.set", "params": {"nope": 1}}, "param_unknown"),
        ({"type": "control.set", "params": {"b": True}}, "bad_message"),
        ({"type": "run.start"}, "run_active"),
        ({"type": "warp.drive"}, "bad_message"),
    ],
)
def test_invalid_controls_are_rejected(api, student, message, code):
    tok, session = student
    with api.websocket_connect(f"/ws/sessions/{session['id']}") as ws:
        auth(ws, tok)
        ws.send_json({"type": "run.start"})
        until(ws, "ack")
        ws.send_json({**message, **({"req": "r"} if code != "bad_message" else {})})
        error, _ = until(ws, "error")
    assert error["code"] == code


def test_messages_without_a_run_and_not_json(api, student):
    tok, session = student
    with api.websocket_connect(f"/ws/sessions/{session['id']}") as ws:
        auth(ws, tok)
        ws.send_json({"type": "control.set", "params": {"b": 0.1}})
        assert ws.receive_json()["code"] == "no_active_run"
        ws.send_json({"type": "run.start", "params": {"L": 2.0}})
        assert ws.receive_json()["code"] == "param_locked"
        ws.send_text("not json")
        assert ws.receive_json()["code"] == "bad_message"
        ws.send_json({"type": "ping", "req": "p"})
        assert ws.receive_json() == {"type": "pong", "req": "p"}


def test_start_with_changes_and_reset(api, student):
    tok, session = student
    with api.websocket_connect(f"/ws/sessions/{session['id']}") as ws:
        auth(ws, tok)
        ws.send_json({"type": "run.start", "params": {"theta0": 45, "m": 2}})
        first = until(ws, "run.started")[0]
        frames(ws, 3)
        ws.send_json({"type": "run.reset", "params": {"theta0": 90}})
        old_summary, _ = until(ws, "run.summary")
        second = until(ws, "run.started")[0]

    assert first["params"]["theta0"] == 45
    assert first["params"]["m"] == 2
    assert old_summary["run_id"] == first["run_id"]
    assert second["run_id"] != first["run_id"]
    assert second["params"]["theta0"] == 90
    assert second["params"]["m"] == 2  # kept from the previous run
    assert second["params"]["L"] == session["variant"]["params"]["L"]


def test_pause_freezes_and_resume_continues(api, student):
    tok, session = student
    with api.websocket_connect(f"/ws/sessions/{session['id']}") as ws:
        auth(ws, tok)
        ws.send_json({"type": "run.start"})
        until(ws, "run.started")
        frames(ws, 5)
        ws.send_json({"type": "run.pause"})
        paused, _ = until(ws, "run.status")
        time.sleep(0.5)  # 5 s of simulation would pass if it kept running
        ws.send_json({"type": "run.resume"})
        resumed, in_between = until(ws, "run.status")

    assert paused["status"] == "paused"
    assert resumed["status"] == "running"
    assert resumed["t"] == paused["t"]  # simulation time froze
    assert not [m for m in in_between if m["type"] == "frames"]  # nothing sent while paused


def test_teacher_watches_but_cannot_control(api, student):
    tok, session = student
    teacher_tok = token(api, TEACHER)
    with api.websocket_connect(f"/ws/sessions/{session['id']}") as ws:
        auth(ws, tok)
        ws.send_json({"type": "run.start"})
        until(ws, "run.started")
        with api.websocket_connect(f"/ws/sessions/{session['id']}") as watcher:
            hello = auth(watcher, teacher_tok)
            assert hello["role"] == "observer"
            assert hello["can_control"] is False
            assert hello["run"]["status"] == "running"
            assert frames(watcher, 3)
            watcher.send_json({"type": "run.stop", "req": "t"})
            assert until(watcher, "error")[0]["code"] == "read_only"


def closed_with(ws):
    with pytest.raises(WebSocketDisconnect) as info:
        ws.receive_json()
    return info.value.code


def test_access_is_checked(api, student):
    _, session = student
    url = f"/ws/sessions/{session['id']}"
    with api.websocket_connect(url) as ws:
        ws.send_json({"type": "auth", "token": token(api, STUDENT2)})
        assert closed_with(ws) == 4404
    with api.websocket_connect(url) as ws:
        ws.send_json({"type": "auth", "token": "garbage"})
        assert closed_with(ws) == 4401
    with api.websocket_connect(url) as ws:
        ws.send_json({"type": "run.start"})  # auth must come first
        assert closed_with(ws) == 4400


def run_status(run_id):
    async def get(s):
        run = await s.get(TwinRun, uuid.UUID(run_id))
        return run.status

    return db(get)


def test_disconnect_pauses_then_stops_after_the_grace_period(api, student):
    tok, session = student
    with api.websocket_connect(f"/ws/sessions/{session['id']}") as ws:
        auth(ws, tok)
        ws.send_json({"type": "run.start"})
        run_id = until(ws, "run.started")[0]["run_id"]
        frames(ws, 3)
    # Tab closed. Grace period is 0.5 s in tests (60 s in production).
    wait_for(lambda: run_status(run_id) is RunStatus.STOPPED)

    async def events(s):
        rows = await s.execute(
            select(ControlEvent.kind, ControlEvent.actor_type)
            .where(ControlEvent.run_id == uuid.UUID(run_id))
            .order_by(ControlEvent.id)
        )
        return [(kind.value, actor.value) for kind, actor in rows]

    assert db(events) == [
        ("start", "student"),
        ("pause", "system"),
        ("stop", "system"),
    ]


def test_coming_back_within_the_grace_period_keeps_the_run(api, student):
    tok, session = student
    url = f"/ws/sessions/{session['id']}"
    with api.websocket_connect(url) as ws:
        auth(ws, tok)
        ws.send_json({"type": "run.start"})
        run_id = until(ws, "run.started")[0]["run_id"]
        frames(ws, 3)
    with api.websocket_connect(url) as ws:
        hello = auth(ws, tok)
        assert hello["run"]["run_id"] == run_id
        assert hello["run"]["status"] == "paused"
        # The last frame comes along, so the tab can draw where the run stopped.
        assert hello["run"]["frame"]["t"] == hello["run"]["t"]
        assert set(hello["run"]["frame"]["v"]) == {"theta", "omega", "Ek", "Ep", "E"}
        time.sleep(1.0)  # longer than the grace period
        assert run_status(run_id) is RunStatus.PAUSED
        ws.send_json({"type": "run.resume"})
        assert until(ws, "run.status")[0]["status"] == "running"
        assert frames(ws, 2)


def test_submitted_session_is_read_only(api, student):
    tok, session = student

    async def submit(s):
        await s.execute(update(LabSession).values(status=SessionStatus.SUBMITTED))
        await s.commit()

    db(submit)
    with api.websocket_connect(f"/ws/sessions/{session['id']}") as ws:
        hello = auth(ws, tok)
        assert hello["can_control"] is False
        ws.send_json({"type": "run.start"})
        assert ws.receive_json()["code"] == "read_only"


def test_submitting_stops_the_run_and_locks_every_tab(api, student):
    tok, session = student
    headers = {"Authorization": f"Bearer {tok}"}
    url = f"/ws/sessions/{session['id']}"
    with api.websocket_connect(url) as ws, api.websocket_connect(url) as second_tab:
        auth(ws, tok)
        auth(second_tab, tok)
        ws.send_json({"type": "run.start"})
        run_id = until(ws, "run.started")[0]["run_id"]
        frames(ws, 3)

        response = api.post(f"/api/sessions/{session['id']}/submission", headers=headers, json={})
        assert response.status_code == 201, response.text

        summary, _ = until(ws, "run.summary")
        closed, _ = until(ws, "session.closed")
        assert summary["run_id"] == run_id and summary["status"] == "stopped"
        assert closed["status"] == "graded"
        assert until(second_tab, "session.closed")[0]["status"] == "graded"
        ws.send_json({"type": "run.start", "req": "late"})
        error, _ = until(ws, "error")
        assert (error["code"], error["req"]) == ("read_only", "late")

    with api.websocket_connect(url) as ws:
        hello = auth(ws, tok)
        assert hello["can_control"] is False and hello["run"] is None
    assert run_status(run_id) is RunStatus.STOPPED

    async def stop_event(s):
        return await s.scalar(
            select(ControlEvent.payload).where(
                ControlEvent.run_id == uuid.UUID(run_id), ControlEvent.kind == ControlKind.STOP
            )
        )

    assert db(stop_event) == {"reason": "submitted"}


def test_server_shutdown_saves_running_runs(student):
    tok, session = student
    with TestClient(app) as api, api.websocket_connect(f"/ws/sessions/{session['id']}") as ws:
        auth(ws, tok)
        ws.send_json({"type": "run.start"})
        run_id = until(ws, "run.started")[0]["run_id"]
        frames(ws, 5)
        ws.close()
    # Leaving the TestClient ran the shutdown: the run was stopped and saved.
    assert run_status(run_id) is RunStatus.STOPPED


def test_runs_left_running_by_a_crash_are_marked_failed_on_startup(student):
    _, session = student

    async def orphan(s):
        twin = await s.scalar(select(TwinModelRecord))
        run = TwinRun(
            session_id=uuid.UUID(session["id"]),
            twin_model_id=twin.id,
            params={},
            status=RunStatus.RUNNING,
        )
        s.add(run)
        await s.commit()
        return str(run.id)

    run_id = db(orphan)
    with TestClient(app):
        pass
    assert run_status(run_id) is RunStatus.FAILED


def test_tutor_sees_the_running_twin_and_applied_proposals_are_logged(api, student):
    tok, session = student
    headers = {"Authorization": f"Bearer {tok}"}
    with api.websocket_connect(f"/ws/sessions/{session['id']}") as ws:
        auth(ws, tok)
        ws.send_json({"type": "run.start"})
        run_id = until(ws, "run.started")[0]["run_id"]
        frames(ws, 5)

        chat = api.post(
            "/api/tutor/conversations", headers=headers, json={"session_id": session["id"]}
        ).json()
        response = api.post(
            f"/api/tutor/conversations/{chat['id']}/messages",
            headers=headers,
            json={"content": "Предложи опыт с затуханием"},
        )
        meta = json.loads(response.text.split("\n\n")[0].split("data: ", 1)[1])
        current = meta["snapshot"]["current_run"]
        assert current["status"] == "running" and current["t_s"] > 0
        assert set(current["values"]) == {"theta", "omega", "Ek", "Ep", "E"}
        assert "event: tool" in response.text  # the demo model proposes b = 0.05

        # The student presses Apply on the card: a normal control.set, marked as from the tutor.
        ws.send_json({"type": "control.set", "params": {"b": 0.05}, "via": "tutor"})
        assert until(ws, "run.params")[0]["changed"] == {"b": 0.05}

    async def payloads(s):
        rows = await s.scalars(
            select(ControlEvent.payload).where(
                ControlEvent.run_id == uuid.UUID(run_id),
                ControlEvent.kind == ControlKind.SET_PARAM,
            )
        )
        return list(rows)

    assert db(payloads) == [{"params": {"b": 0.05}, "via": "tutor"}]
