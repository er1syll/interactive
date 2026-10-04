import asyncio
import math

import pytest
from conftest import ADMIN, STUDENT1, STUDENT2, TEACHER, demo_assignment_id, login
from sqlalchemy import text
from twinlab_engine.models.pendulum import exact_period

from app.core.db import SessionLocal

pytestmark = pytest.mark.usefixtures("clean")


async def start(client, email=STUDENT1) -> tuple[dict, dict[str, str]]:
    headers = await login(client, email)
    assignment_id = await demo_assignment_id(client, headers)
    response = await client.post(f"/api/assignments/{assignment_id}/sessions", headers=headers)
    assert response.status_code in (200, 201), response.text
    return response.json(), headers


def correct_answers(session: dict) -> dict[str, float | int]:
    """Right answers to Lab 1 for this session's variant."""
    p = session["variant"]["params"]
    t1, t2, t3, t4 = (task["id"] for task in session["lab"]["tasks"])
    t0 = 2 * math.pi * math.sqrt(p["L"] / p["g"])
    return {
        t1: exact_period(p["L"], p["g"], p["theta0"]),
        t2: t0,
        t3: 100 * (exact_period(p["L"], p["g"], 90) / t0 - 1),
        t4: 2,
    }


async def submit(client, session, headers, answers=None, **body):
    if answers is not None:
        body["answers"] = answers
    return await client.post(
        f"/api/sessions/{session['id']}/submission", headers=headers, json=body
    )


async def set_due_in_past() -> None:
    async with SessionLocal() as db:
        await db.execute(
            text(
                "UPDATE assignments SET opens_at = now() - interval '2 days', "
                "due_at = now() - interval '1 hour'"
            )
        )
        await db.commit()


async def test_all_correct_scores_full_marks(client):
    session, headers = await start(client)

    response = await submit(client, session, headers, correct_answers(session))

    assert response.status_code == 201, response.text
    result = response.json()
    assert result["auto_score"] == 10 and result["final_score"] == 10
    assert result["max_score"] == 10
    assert result["session_status"] == "graded"
    assert result["status"] == "auto_graded"
    assert result["is_late"] is False
    assert [a["is_correct"] for a in result["answers"]] == [True] * 4
    assert [a["score"] for a in result["answers"]] == [3, 2, 3, 2]
    # Before the due date a student doesn't see the correct values.
    assert result["expected_visible"] is False
    assert all(a["expected"] is None for a in result["answers"])
    assert result["variant_params"] == session["variant"]["params"]


async def test_partial_credit_and_missing_answers(client):
    session, headers = await start(client)
    right = correct_answers(session)
    t1, t2, t3, t4 = right
    answers = {
        t1: right[t1] * 1.03,  # outside 2 %
        t2: round(right[t2], 2),  # rounded to 0.01 s: inside 1 %
        t4: 0,  # wrong choice; t3 not answered
    }

    result = (await submit(client, session, headers, answers)).json()

    by_task = {a["task"]["id"]: a for a in result["answers"]}
    assert [by_task[t]["is_correct"] for t in (t1, t2, t3, t4)] == [False, True, False, False]
    assert by_task[t3]["answer"] is None
    assert result["auto_score"] == 2


async def test_saved_draft_is_submitted_when_no_answers_are_sent(client):
    session, headers = await start(client)
    right = correct_answers(session)
    t1 = next(iter(right))
    await client.put(
        f"/api/sessions/{session['id']}/draft", headers=headers, json={"answers": {t1: right[t1]}}
    )

    result = (await submit(client, session, headers)).json()

    assert result["auto_score"] == 3
    assert result["answers"][0]["answer"] == pytest.approx(right[t1])


async def test_the_session_ends_and_cannot_be_submitted_twice(client):
    session, headers = await start(client)
    submitted = (await submit(client, session, headers, {})).json()

    again = await submit(client, session, headers, {})
    draft = await client.put(
        f"/api/sessions/{session['id']}/draft", headers=headers, json={"answers": {}}
    )
    view = (await client.get(f"/api/sessions/{session['id']}", headers=headers)).json()

    assert again.status_code == 409
    assert draft.status_code == 409
    assert view["status"] == "graded"
    assert view["ended_at"] is not None
    assert view["submission_id"] == submitted["id"]


async def test_double_click_grades_once(client):
    session, headers = await start(client)

    responses = await asyncio.gather(
        submit(client, session, headers, {}), submit(client, session, headers, {})
    )

    assert sorted(r.status_code for r in responses) == [201, 409]


@pytest.mark.parametrize(("task_index", "value"), [(0, "two"), (0, True), (3, 3), (3, 1.0)])
async def test_invalid_answers_are_rejected_and_session_stays_open(client, task_index, value):
    session, headers = await start(client)
    task_id = session["lab"]["tasks"][task_index]["id"]

    response = await submit(client, session, headers, {task_id: value})

    assert response.status_code == 422
    view = (await client.get(f"/api/sessions/{session['id']}", headers=headers)).json()
    assert view["status"] == "active"


async def test_unknown_task_is_rejected(client):
    session, headers = await start(client)
    response = await submit(client, session, headers, {"00000000-0000-0000-0000-000000000001": 1.0})
    assert response.status_code == 422


async def test_late_submission_is_flagged_and_shows_expected_values(client):
    session, headers = await start(client)
    await set_due_in_past()

    result = (await submit(client, session, headers, {})).json()

    assert result["is_late"] is True
    assert result["expected_visible"] is True
    expected = [a["expected"] for a in result["answers"]]
    right = list(correct_answers(session).values())
    assert expected[0]["value"] == pytest.approx(right[0])
    assert expected[0]["tolerance_pct"] == 2
    assert expected[3] == {"value": None, "tolerance": None, "tolerance_pct": None, "choice": 2}


@pytest.mark.parametrize("email", [TEACHER, ADMIN])
async def test_teacher_sees_the_submission_with_expected_values(client, email):
    session, headers = await start(client)
    submitted = (await submit(client, session, headers, correct_answers(session))).json()
    teacher = await login(client, email)

    response = await client.get(f"/api/submissions/{submitted['id']}", headers=teacher)

    assert response.status_code == 200
    result = response.json()
    assert result["student"]["email"] == STUDENT1
    assert result["expected_visible"] is True
    assert all(a["expected"] is not None for a in result["answers"])


async def test_other_students_cannot_see_or_submit_it(client):
    session, headers = await start(client)
    submitted = (await submit(client, session, headers, {})).json()
    other = await login(client, STUDENT2)

    assert (
        await client.get(f"/api/submissions/{submitted['id']}", headers=other)
    ).status_code == 404
    assert (await submit(client, session, other, {})).status_code == 404
    missing = "00000000-0000-0000-0000-000000000000"
    assert (await client.get(f"/api/submissions/{missing}", headers=other)).status_code == 404


async def test_teacher_cannot_submit_for_the_student(client):
    session, _ = await start(client)
    teacher = await login(client, TEACHER)
    assert (await submit(client, session, teacher, {})).status_code == 403


async def test_scores_show_up_for_student_and_teacher(client):
    session, headers = await start(client)
    submitted = (await submit(client, session, headers, correct_answers(session))).json()

    summary = (await client.get("/api/assignments", headers=headers)).json()[0]
    detail = (
        await client.get(f"/api/assignments/{session['assignment_id']}", headers=headers)
    ).json()
    teacher = await login(client, TEACHER)
    table = (
        await client.get(
            f"/api/assignments/{session['assignment_id']}/submissions", headers=teacher
        )
    ).json()

    assert summary["my_progress"] == "graded" and summary["my_score"] == 10
    assert detail["my_score"] == 10
    assert detail["my_sessions"][0]["submission_id"] == submitted["id"]
    assert detail["my_sessions"][0]["score"] == 10
    row = next(r for r in table["rows"] if r["student"]["email"] == STUDENT1)
    assert row["progress"] == "graded"
    assert row["submission"]["id"] == submitted["id"]
    assert row["submission"]["auto_score"] == 10


async def test_a_new_attempt_keeps_the_variant_and_the_latest_score_counts(client):
    session, headers = await start(client)
    await submit(client, session, headers, correct_answers(session))
    second, _ = await start(client)
    result = (await submit(client, second, headers, {})).json()

    summary = (await client.get("/api/assignments", headers=headers)).json()[0]

    assert second["id"] != session["id"] and second["attempt_no"] == 2
    assert second["variant"] == session["variant"]
    assert result["attempts_used"] == 2 and result["max_attempts"] == 3
    assert summary["my_score"] == 0
