import asyncio
import uuid

import pytest
from conftest import ADMIN, STUDENT1, STUDENT2, TEACHER, demo_assignment_id, login
from sqlalchemy import text, update
from twinlab_engine.models.pendulum import Pendulum

from app.core.db import SessionLocal
from app.core.security import hash_password
from app.labs.variants import build_variant
from app.models import Assignment, LabSession, User
from app.models.enums import Role, SessionStatus

pytestmark = pytest.mark.usefixtures("clean")


async def test_student_sees_their_assignment_with_progress(client):
    headers = await login(client, STUDENT1)
    response = await client.get("/api/assignments", headers=headers)

    assert response.status_code == 200
    [item] = response.json()
    assert item["lab"]["slug"] == "pendulum-period"
    assert item["lab"]["twin_key"] == "pendulum"
    assert item["course"]["code"] == "PHY101"
    assert item["group"]["name"] == "VT-22-1"
    assert item["max_score"] == 10
    assert item["is_open"] is True
    assert item["is_overdue"] is False
    assert item["my_progress"] == "not_started"
    assert item["attempts_used"] == 0


@pytest.mark.parametrize("email", [TEACHER, ADMIN])
async def test_teacher_and_admin_see_it_without_progress(client, email):
    [item] = (await client.get("/api/assignments", headers=await login(client, email))).json()
    assert item["my_progress"] is None


async def outsider_headers(client) -> dict[str, str]:
    async with SessionLocal() as session:
        session.add(
            User(
                email="outsider@test.local",
                full_name="Outsider",
                role=Role.STUDENT,
                password_hash=hash_password("outsider-password"),
            )
        )
        await session.commit()
    return await login(client, "outsider@test.local", "outsider-password")


async def test_student_outside_the_group_sees_nothing(client):
    headers = await outsider_headers(client)
    assignment_id = await demo_assignment_id(client, await login(client, STUDENT1))

    assert (await client.get("/api/assignments", headers=headers)).json() == []
    assert (
        await client.get(f"/api/assignments/{assignment_id}", headers=headers)
    ).status_code == 404
    start = await client.post(f"/api/assignments/{assignment_id}/sessions", headers=headers)
    assert start.status_code == 404


async def test_detail_shows_tasks_without_answers(client):
    headers = await login(client, STUDENT1)
    assignment_id = await demo_assignment_id(client, headers)

    response = await client.get(f"/api/assignments/{assignment_id}", headers=headers)

    assert response.status_code == 200
    lab = response.json()["lab"]
    assert len(lab["tasks"]) == 4
    for task in lab["tasks"]:
        assert "answer_expr" not in task
        assert "correct_choice" not in task
        assert "tolerance_pct" not in task
    assert lab["tasks"][3]["choices"] == ["Увеличится", "Уменьшится", "Не изменится"]
    assert response.json()["my_sessions"] == []


async def test_start_creates_session_with_the_students_variant(client):
    headers = await login(client, STUDENT1)
    assignment_id = await demo_assignment_id(client, headers)

    response = await client.post(f"/api/assignments/{assignment_id}/sessions", headers=headers)

    assert response.status_code == 201
    body = response.json()
    me = (await client.get("/api/me", headers=headers)).json()
    expected, _ = build_variant(
        Pendulum,
        {"L": {"min": 0.5, "max": 1.5, "step": 0.1}, "theta0": {"choices": [5, 8, 10]}},
        {"b": 0.0},
        uuid.UUID(assignment_id),
        uuid.UUID(me["id"]),
    )
    assert body["variant"]["params"] == expected
    assert body["variant"]["locked"] == ["L", "g"]
    assert body["twin"]["key"] == "pendulum"
    assert body["twin"]["param_schema"]["x-live"] == ["b"]
    assert body["attempt_no"] == 1
    assert body["status"] == "active"
    assert body["draft_answers"] == {}
    assert body["runs"] == []
    assert len(body["lab"]["tasks"]) == 4


async def test_starting_again_resumes_the_active_session(client):
    headers = await login(client, STUDENT1)
    assignment_id = await demo_assignment_id(client, headers)

    first = await client.post(f"/api/assignments/{assignment_id}/sessions", headers=headers)
    again = await client.post(f"/api/assignments/{assignment_id}/sessions", headers=headers)

    assert again.status_code == 200
    assert again.json()["id"] == first.json()["id"]
    [item] = (await client.get("/api/assignments", headers=headers)).json()
    assert item["my_progress"] == "in_progress"
    assert item["attempts_used"] == 1


async def finish_sessions() -> None:
    async with SessionLocal() as session:
        await session.execute(update(LabSession).values(status=SessionStatus.SUBMITTED))
        await session.commit()


async def test_new_attempt_keeps_the_same_variant(client):
    headers = await login(client, STUDENT1)
    assignment_id = await demo_assignment_id(client, headers)
    first = (
        await client.post(f"/api/assignments/{assignment_id}/sessions", headers=headers)
    ).json()
    await finish_sessions()

    second = await client.post(f"/api/assignments/{assignment_id}/sessions", headers=headers)

    assert second.status_code == 201
    assert second.json()["attempt_no"] == 2
    assert second.json()["variant"] == first["variant"]


async def test_no_attempts_left(client):
    headers = await login(client, STUDENT1)
    assignment_id = await demo_assignment_id(client, headers)
    async with SessionLocal() as session:
        await session.execute(update(Assignment).values(max_attempts=1))
        await session.commit()
    await client.post(f"/api/assignments/{assignment_id}/sessions", headers=headers)
    await finish_sessions()

    response = await client.post(f"/api/assignments/{assignment_id}/sessions", headers=headers)
    assert response.status_code == 409
    assert "attempts" in response.json()["detail"]


async def test_cannot_start_before_it_opens(client):
    headers = await login(client, STUDENT1)
    assignment_id = await demo_assignment_id(client, headers)
    async with SessionLocal() as session:
        await session.execute(text("UPDATE assignments SET opens_at = now() + interval '1 day'"))
        await session.commit()

    response = await client.post(f"/api/assignments/{assignment_id}/sessions", headers=headers)
    assert response.status_code == 409
    assert "not open yet" in response.json()["detail"]


async def test_hardware_mode_not_available_yet(client):
    headers = await login(client, STUDENT1)
    assignment_id = await demo_assignment_id(client, headers)
    response = await client.post(
        f"/api/assignments/{assignment_id}/sessions", headers=headers, json={"mode": "hardware"}
    )
    assert response.status_code == 409


async def test_only_students_start_sessions(client):
    headers = await login(client, TEACHER)
    assignment_id = await demo_assignment_id(client, headers)
    response = await client.post(f"/api/assignments/{assignment_id}/sessions", headers=headers)
    assert response.status_code == 403


async def test_teacher_sees_every_student_in_the_group(client):
    student = await login(client, STUDENT1)
    assignment_id = await demo_assignment_id(client, student)
    await client.post(f"/api/assignments/{assignment_id}/sessions", headers=student)

    response = await client.get(
        f"/api/assignments/{assignment_id}/submissions", headers=await login(client, TEACHER)
    )

    assert response.status_code == 200
    body = response.json()
    assert body["max_score"] == 10
    progress = {row["student"]["email"]: row["progress"] for row in body["rows"]}
    assert progress == {
        STUDENT1: "in_progress",
        STUDENT2: "not_started",
        "student3@example.com": "not_started",
    }
    assert all(row["submission"] is None for row in body["rows"])


async def test_students_cannot_see_the_teacher_table(client):
    headers = await login(client, STUDENT1)
    assignment_id = await demo_assignment_id(client, headers)
    response = await client.get(f"/api/assignments/{assignment_id}/submissions", headers=headers)
    assert response.status_code == 403


async def test_double_click_on_start_gives_one_session(client):
    headers = await login(client, STUDENT1)
    assignment_id = await demo_assignment_id(client, headers)
    url = f"/api/assignments/{assignment_id}/sessions"

    first, second = await asyncio.gather(
        client.post(url, headers=headers), client.post(url, headers=headers)
    )

    assert {first.status_code, second.status_code} <= {200, 201}, (first.text, second.text)
    assert first.json()["id"] == second.json()["id"]
    [item] = (await client.get("/api/assignments", headers=headers)).json()
    assert item["attempts_used"] == 1
