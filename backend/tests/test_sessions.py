import pytest
from conftest import ADMIN, STUDENT1, STUDENT2, TEACHER, demo_assignment_id, login
from sqlalchemy import update

from app.core.db import SessionLocal
from app.models import LabSession
from app.models.enums import SessionStatus

pytestmark = pytest.mark.usefixtures("clean")


async def start(client, email=STUDENT1) -> tuple[dict, dict[str, str]]:
    headers = await login(client, email)
    assignment_id = await demo_assignment_id(client, headers)
    response = await client.post(f"/api/assignments/{assignment_id}/sessions", headers=headers)
    assert response.status_code in (200, 201), response.text
    return response.json(), headers


async def test_student_reads_their_own_session(client):
    session, headers = await start(client)
    response = await client.get(f"/api/sessions/{session['id']}", headers=headers)
    assert response.status_code == 200
    assert response.json()["variant"] == session["variant"]


async def test_another_student_gets_404(client):
    session, _ = await start(client, STUDENT1)
    other = await login(client, STUDENT2)
    assert (await client.get(f"/api/sessions/{session['id']}", headers=other)).status_code == 404


@pytest.mark.parametrize("email", [TEACHER, ADMIN])
async def test_teacher_and_admin_can_read_it(client, email):
    session, _ = await start(client)
    headers = await login(client, email)
    response = await client.get(f"/api/sessions/{session['id']}", headers=headers)
    assert response.status_code == 200
    assert response.json()["student"]["email"] == STUDENT1


async def test_unknown_session_is_404(client):
    headers = await login(client, STUDENT1)
    response = await client.get(
        "/api/sessions/00000000-0000-0000-0000-000000000000", headers=headers
    )
    assert response.status_code == 404


async def test_draft_is_saved_and_returned(client):
    session, headers = await start(client)
    t1, t2, t3, t4 = (task["id"] for task in session["lab"]["tasks"])

    response = await client.put(
        f"/api/sessions/{session['id']}/draft",
        headers=headers,
        json={"answers": {t1: 2.01, t2: 2, t4: 2, t3: None}},
    )

    assert response.status_code == 200
    saved = (await client.get(f"/api/sessions/{session['id']}", headers=headers)).json()
    assert saved["draft_answers"] == {t1: 2.01, t2: 2, t3: None, t4: 2}


@pytest.mark.parametrize(
    ("task_index", "value"),
    [
        (0, "two"),  # numeric needs a number
        (0, True),  # booleans are not numbers here
        (3, 5),  # no choice 5
        (3, 1.5),  # choice index must be an integer
    ],
)
async def test_invalid_draft_values_rejected(client, task_index, value):
    session, headers = await start(client)
    task_id = session["lab"]["tasks"][task_index]["id"]
    response = await client.put(
        f"/api/sessions/{session['id']}/draft", headers=headers, json={"answers": {task_id: value}}
    )
    assert response.status_code == 422


async def test_draft_rejects_tasks_from_other_labs(client):
    session, headers = await start(client)
    response = await client.put(
        f"/api/sessions/{session['id']}/draft",
        headers=headers,
        json={"answers": {"00000000-0000-0000-0000-000000000000": 1}},
    )
    assert response.status_code == 422


async def test_teacher_cannot_edit_a_students_draft(client):
    session, _ = await start(client)
    task_id = session["lab"]["tasks"][0]["id"]
    response = await client.put(
        f"/api/sessions/{session['id']}/draft",
        headers=await login(client, TEACHER),
        json={"answers": {task_id: 1.0}},
    )
    assert response.status_code == 403


async def test_draft_locked_after_submission(client):
    session, headers = await start(client)
    async with SessionLocal() as db:
        await db.execute(update(LabSession).values(status=SessionStatus.SUBMITTED))
        await db.commit()
    task_id = session["lab"]["tasks"][0]["id"]
    response = await client.put(
        f"/api/sessions/{session['id']}/draft", headers=headers, json={"answers": {task_id: 1.0}}
    )
    assert response.status_code == 409
