import csv
import io
import math
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from conftest import STUDENT1, STUDENT2, TEACHER, demo_assignment_id, login
from sqlalchemy import select

from app.core.db import SessionLocal
from app.models import Telemetry, TwinModelRecord, TwinRun
from app.models.enums import TelemetrySource

pytestmark = pytest.mark.usefixtures("clean")

SAMPLES = 3000  # 30 s at 100 Hz


async def make_run(session_id: str | None) -> str:
    """A finished run with theta/omega samples (Step 5's engine will write these)."""
    started = datetime(2026, 10, 3, 12, 0, tzinfo=UTC)
    async with SessionLocal() as db:
        twin = await db.scalar(select(TwinModelRecord).where(TwinModelRecord.key == "pendulum"))
        run = TwinRun(
            session_id=uuid.UUID(session_id) if session_id else None,
            twin_model_id=twin.id,
            params={"L": 1.0},
            started_at=started,
        )
        db.add(run)
        await db.flush()
        for i in range(SAMPLES):
            t = i / 100
            time = started + timedelta(seconds=t)
            db.add(
                Telemetry(
                    run_id=run.id,
                    signal="theta",
                    source=TelemetrySource.SIM,
                    time=time,
                    value=0.17 * math.cos(3.13 * t),
                )
            )
            db.add(
                Telemetry(
                    run_id=run.id,
                    signal="omega",
                    source=TelemetrySource.SIM,
                    time=time,
                    value=-0.53 * math.sin(3.13 * t),
                )
            )
        await db.commit()
        return str(run.id)


async def student_run(client) -> tuple[str, dict[str, str]]:
    headers = await login(client, STUDENT1)
    assignment_id = await demo_assignment_id(client, headers)
    session = (
        await client.post(f"/api/assignments/{assignment_id}/sessions", headers=headers)
    ).json()
    return await make_run(session["id"]), headers


async def test_telemetry_is_downsampled_for_charts(client):
    run_id, headers = await student_run(client)

    response = await client.get(f"/api/runs/{run_id}/telemetry?max_points=500", headers=headers)

    assert response.status_code == 200
    body = response.json()
    assert body["downsampled"] is True
    assert set(body["signals"]) == {"theta", "omega"}
    theta = body["signals"]["theta"]
    assert len(theta["t"]) == len(theta["v"]) <= 500
    assert theta["t"][0] == 0.0
    assert theta["v"][0] == pytest.approx(0.17)


async def test_signal_filter_and_full_resolution(client):
    run_id, headers = await student_run(client)
    response = await client.get(
        f"/api/runs/{run_id}/telemetry?signals=theta&max_points=20000", headers=headers
    )
    body = response.json()
    assert list(body["signals"]) == ["theta"]
    assert len(body["signals"]["theta"]["t"]) == SAMPLES
    assert body["downsampled"] is False


async def test_run_appears_in_the_session(client):
    run_id, headers = await student_run(client)
    [item] = (await client.get("/api/assignments", headers=headers)).json()
    detail = (await client.get(f"/api/assignments/{item['id']}", headers=headers)).json()
    session_id = detail["my_sessions"][0]["id"]
    session = (await client.get(f"/api/sessions/{session_id}", headers=headers)).json()
    assert [run["id"] for run in session["runs"]] == [run_id]


async def test_csv_export_has_every_sample(client):
    run_id, headers = await student_run(client)

    response = await client.get(f"/api/runs/{run_id}/telemetry.csv", headers=headers)

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/csv")
    assert f'filename="run-{run_id}.csv"' in response.headers["content-disposition"]
    rows = list(csv.reader(io.StringIO(response.text)))
    assert rows[0] == ["t_s", "omega", "theta"]
    assert len(rows) == SAMPLES + 1
    assert float(rows[1][0]) == 0.0
    assert float(rows[1][2]) == pytest.approx(0.17)


async def test_other_students_cannot_read_the_run(client):
    run_id, _ = await student_run(client)
    other = await login(client, STUDENT2)
    assert (await client.get(f"/api/runs/{run_id}/telemetry", headers=other)).status_code == 404
    assert (await client.get(f"/api/runs/{run_id}/telemetry.csv", headers=other)).status_code == 404


async def test_sandbox_runs_are_teacher_only(client):
    run_id = await make_run(None)
    student = await login(client, STUDENT1)
    teacher = await login(client, TEACHER)
    assert (await client.get(f"/api/runs/{run_id}/telemetry", headers=student)).status_code == 404
    assert (await client.get(f"/api/runs/{run_id}/telemetry", headers=teacher)).status_code == 200


async def test_unknown_run_is_404(client):
    headers = await login(client, STUDENT1)
    response = await client.get(f"/api/runs/{uuid.uuid4()}/telemetry", headers=headers)
    assert response.status_code == 404
