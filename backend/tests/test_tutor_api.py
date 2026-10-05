import json
from datetime import UTC, datetime

import pytest
from conftest import STUDENT1, STUDENT2, TEACHER, demo_assignment_id, login
from sqlalchemy import select, text
from twinlab_engine.models.pendulum import exact_period

from app.core.db import SessionLocal
from app.llm import LLMError
from app.llm.fake import FakeLLM, FakeRound
from app.main import app
from app.models import TutorMessage, TwinModelRecord, TwinRun
from app.models.enums import RunStatus
from app.tutor.guard import MASK
from app.tutor.router import tutor_limiter

pytestmark = pytest.mark.usefixtures("clean")


@pytest.fixture
def llm():
    """Replace the app's model with a scripted fake for one test."""
    original = app.state.llm
    fake = FakeLLM()
    app.state.llm = fake
    yield fake
    app.state.llm = original


async def start(client, email=STUDENT1):
    headers = await login(client, email)
    assignment_id = await demo_assignment_id(client, headers)
    response = await client.post(f"/api/assignments/{assignment_id}/sessions", headers=headers)
    assert response.status_code in (200, 201), response.text
    return response.json(), headers


async def open_chat(client, session, headers):
    response = await client.post(
        "/api/tutor/conversations", headers=headers, json={"session_id": session["id"]}
    )
    assert response.status_code in (200, 201), response.text
    return response.json()


async def ask(client, conversation, headers, content="Как измерить период?"):
    response = await client.post(
        f"/api/tutor/conversations/{conversation['id']}/messages",
        headers=headers,
        json={"content": content},
    )
    return response


def sse_events(body: str) -> list[tuple[str, dict]]:
    events = []
    for block in body.strip().split("\n\n"):
        fields = dict(line.split(": ", 1) for line in block.split("\n"))
        events.append((fields["event"], json.loads(fields["data"])))
    return events


def answer_text(events) -> str:
    return "".join(data["text"] for kind, data in events if kind == "token")


async def set_assignment(sql: str) -> None:
    async with SessionLocal() as db:
        await db.execute(text(f"UPDATE assignments SET {sql}"))
        await db.commit()


async def test_a_session_has_one_chat(client):
    session, headers = await start(client)

    first = await client.post(
        "/api/tutor/conversations", headers=headers, json={"session_id": session["id"]}
    )
    again = await client.post(
        "/api/tutor/conversations", headers=headers, json={"session_id": session["id"]}
    )

    assert first.status_code == 201 and again.status_code == 200
    assert first.json()["id"] == again.json()["id"]
    chat = first.json()
    assert chat["tutor_mode"] == "hints"
    assert chat["guard_active"] is True
    assert chat["provider"] == "fake"
    assert chat["messages"] == []


async def test_only_the_student_opens_the_chat(client):
    session, _ = await start(client)
    teacher = await login(client, TEACHER)
    other = await login(client, STUDENT2)
    body = {"session_id": session["id"]}
    assert (
        await client.post("/api/tutor/conversations", headers=teacher, json=body)
    ).status_code == 403
    assert (
        await client.post("/api/tutor/conversations", headers=other, json=body)
    ).status_code == 404


async def test_tutor_off_means_no_chat(client):
    session, headers = await start(client)
    await set_assignment("tutor_mode = 'off'")
    response = await client.post(
        "/api/tutor/conversations", headers=headers, json={"session_id": session["id"]}
    )
    assert response.status_code == 403


async def test_answer_streams_and_is_saved(client, llm):
    llm.script = [[FakeRound("Сравните период на графике с формулой.")]]
    session, headers = await start(client)
    chat = await open_chat(client, session, headers)

    response = await ask(client, chat, headers)

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    events = sse_events(response.text)
    kinds = [kind for kind, _ in events]
    assert kinds[0] == "meta" and kinds[-1] == "done"
    assert answer_text(events) == "Сравните период на графике с формулой."
    meta, done = events[0][1], events[-1][1]
    assert meta["snapshot"]["current_run"] is None
    assert meta["snapshot"]["finished_runs"] == 0
    assert done["stop"] == "end" and done["flagged"] is False
    assert done["usage"]["output"] == 60

    history = (await client.get(f"/api/tutor/conversations/{chat['id']}", headers=headers)).json()
    assert [(m["role"], m["content"]) for m in history["messages"]] == [
        ("user", "Как измерить период?"),
        ("assistant", "Сравните период на графике с формулой."),
    ]
    async with SessionLocal() as db:
        saved = await db.get(TutorMessage, done["message_id"])
        assert saved.model == "fake-tutor"
        assert saved.twin_snapshot["finished_runs"] == 0
        assert saved.input_tokens > 0


async def test_the_model_gets_the_lab_but_no_answers_and_no_personal_data(client, llm):
    session, headers = await start(client)
    chat = await open_chat(client, session, headers)
    await ask(client, chat, headers)

    request = llm.requests[0]
    everything = request["instructions"] + "".join(m.content for m in request["messages"])
    lab_context = request["messages"][0]
    assert lab_context.role == "developer" and "<lab_context>" in lab_context.content
    assert "Период по формуле малых колебаний" in lab_context.content  # task prompts
    for leak in ("T_exact", "answer_expr", "correct_choice", "tolerance"):
        assert leak not in everything
    for personal in (STUDENT1, "Айгерим", session["student"]["id"]):
        assert personal not in everything
    assert request["messages"][-2].role == "developer"
    assert "<twin_snapshot>" in request["messages"][-2].content
    assert request["messages"][-1].content == "Как измерить период?"
    assert {tool.name for tool in request["tools"]} == {"get_run_metrics", "propose_parameters"}
    names = request["tools"][1].parameters["properties"]["changes"]["items"]["properties"]["name"]
    assert "L" not in names["enum"] and "g" not in names["enum"]  # locked by the variant


async def test_history_goes_back_to_the_model(client, llm):
    llm.script = [[FakeRound("Первый ответ.")], [FakeRound("Второй ответ.")]]
    session, headers = await start(client)
    chat = await open_chat(client, session, headers)
    await ask(client, chat, headers, "Вопрос один")
    await ask(client, chat, headers, "Вопрос два")

    messages = [(m.role, m.content) for m in llm.requests[1]["messages"]]
    assert ("user", "Вопрос один") in messages
    assert ("assistant", "Первый ответ.") in messages
    assert messages[-1] == ("user", "Вопрос два")


def expected_period(session) -> float:
    p = session["variant"]["params"]
    return exact_period(p["L"], p["g"], p["theta0"])


async def test_hints_mode_masks_a_leaked_answer_and_flags_it(client, llm):
    session, headers = await start(client)
    period = expected_period(session)
    llm.script = [[FakeRound(f"Ваш период примерно {period:.3f} с, ", []), FakeRound("проверьте.")]]
    chat = await open_chat(client, session, headers)

    events = sse_events((await ask(client, chat, headers)).text)

    shown = answer_text(events)
    assert MASK in shown
    assert f"{period:.3f}" not in shown
    assert events[-1][1]["flagged"] is True
    teacher = await login(client, TEACHER)
    history = (await client.get(f"/api/tutor/conversations/{chat['id']}", headers=teacher)).json()
    assert history["messages"][-1]["flagged"] is True
    assert f"{period:.3f}" not in history["messages"][-1]["content"]


@pytest.mark.parametrize(
    "change",
    [
        "tutor_mode = 'full'",
        "opens_at = now() - interval '2 days', due_at = now() - interval '1 hour'",
    ],
)
async def test_no_masking_in_full_mode_or_after_the_due_date(client, llm, change):
    session, headers = await start(client)
    period = expected_period(session)
    llm.script = [[FakeRound(f"T = {period:.3f} s.")]]
    chat = await open_chat(client, session, headers)
    await set_assignment(change)

    events = sse_events((await ask(client, chat, headers)).text)

    assert answer_text(events) == f"T = {period:.3f} s."
    assert events[-1][1]["flagged"] is False


async def test_proposal_is_validated_and_sent_as_a_card(client, llm):
    good = {"changes": [{"name": "b", "value": 0.05}], "reason": "Смотрите на амплитуду."}
    locked = {"changes": [{"name": "L", "value": 1.4}], "reason": "Длиннее нить."}
    too_big = {"changes": [{"name": "b", "value": 50}], "reason": "Очень сильно."}
    llm.script = [
        [
            FakeRound(
                "Попробуйте опыт.",
                [
                    ("propose_parameters", good),
                    ("propose_parameters", locked),
                    ("propose_parameters", too_big),
                ],
            )
        ]
    ]
    session, headers = await start(client)
    chat = await open_chat(client, session, headers)

    events = sse_events((await ask(client, chat, headers)).text)

    cards = [data for kind, data in events if kind == "tool"]
    assert cards == [
        {
            "name": "propose_parameters",
            "input": {
                "changes": {"b": 0.05},
                "reason": "Смотрите на амплитуду.",
                "live": ["b"],
                "needs_reset": [],
            },
        }
    ]
    history = (await client.get(f"/api/tutor/conversations/{chat['id']}", headers=headers)).json()
    assert history["messages"][-1]["proposals"] == [cards[0]["input"]]
    async with SessionLocal() as db:
        saved = await db.get(TutorMessage, events[-1][1]["message_id"])
    results = [call["result"] for call in saved.tool_calls["calls"]]
    assert results[0]["ok"] is True
    assert "locked" in results[1]["error"]
    assert results[2]["ok"] is False


async def test_run_metrics_tool_reads_finished_runs(client, llm):
    session, headers = await start(client)
    async with SessionLocal() as db:
        twin_id = await db.scalar(select(TwinModelRecord.id))
        for period in (2.11, 2.12):
            db.add(
                TwinRun(
                    session_id=session["id"],
                    twin_model_id=twin_id,
                    params=session["variant"]["params"],
                    status=RunStatus.STOPPED,
                    started_at=datetime.now(UTC),
                    metrics={"period_s": period},
                )
            )
        await db.commit()
    llm.script = [
        [
            FakeRound("", [("get_run_metrics", {"which": "latest"})]),
            FakeRound("", [("get_run_metrics", {"which": "all"})]),
            FakeRound("Готово."),
        ]
    ]
    chat = await open_chat(client, session, headers)

    events = sse_events((await ask(client, chat, headers)).text)

    assert events[0][1]["snapshot"]["finished_runs"] == 2
    async with SessionLocal() as db:
        saved = await db.get(TutorMessage, events[-1][1]["message_id"])
    latest, everything = (call["result"]["runs"] for call in saved.tool_calls["calls"])
    assert len(latest) == 1 and len(everything) == 2
    assert {r["metrics"]["period_s"] for r in everything} == {2.11, 2.12}


async def test_provider_failure_is_reported_in_the_stream(client, llm):
    class Broken(FakeLLM):
        async def turn(self, **kwargs):
            yield  # pragma: no cover - makes this an async generator
            raise LLMError("quota exceeded")

    app.state.llm = Broken()
    session, headers = await start(client)
    chat = await open_chat(client, session, headers)

    events = sse_events((await ask(client, chat, headers)).text)

    errors = [data for kind, data in events if kind == "error"]
    assert [e["code"] for e in errors] == ["llm_unavailable"]
    assert events[-1][1]["stop"] == "error"


async def test_questions_per_hour_are_limited(client, llm, monkeypatch):
    monkeypatch.setattr(tutor_limiter, "limit", 2)
    session, headers = await start(client)
    chat = await open_chat(client, session, headers)
    assert (await ask(client, chat, headers)).status_code == 200
    assert (await ask(client, chat, headers)).status_code == 200

    third = await ask(client, chat, headers)

    assert third.status_code == 429
    assert int(third.headers["Retry-After"]) > 0


@pytest.mark.parametrize("content", ["", "x" * 2001])
async def test_question_length_is_checked(client, llm, content):
    session, headers = await start(client)
    chat = await open_chat(client, session, headers)
    assert (await ask(client, chat, headers, content)).status_code == 422


async def test_teacher_reads_but_cannot_ask(client, llm):
    session, headers = await start(client)
    chat = await open_chat(client, session, headers)
    await ask(client, chat, headers)
    teacher = await login(client, TEACHER)
    other = await login(client, STUDENT2)

    read = await client.get(f"/api/tutor/conversations/{chat['id']}", headers=teacher)
    asked = await ask(client, chat, teacher)
    hidden = await client.get(f"/api/tutor/conversations/{chat['id']}", headers=other)

    assert read.status_code == 200 and len(read.json()["messages"]) == 2
    assert asked.status_code == 403
    assert hidden.status_code == 404


async def test_rating_an_answer(client, llm):
    session, headers = await start(client)
    chat = await open_chat(client, session, headers)
    done = sse_events((await ask(client, chat, headers)).text)[-1][1]
    url = f"/api/tutor/messages/{done['message_id']}/rating"

    assert (await client.put(url, headers=headers, json={"rating": 1})).status_code == 204
    history = (await client.get(f"/api/tutor/conversations/{chat['id']}", headers=headers)).json()
    assert history["messages"][-1]["rating"] == 1
    assert (await client.put(url, headers=headers, json={"rating": None})).status_code == 204
    assert (await client.put(url, headers=headers, json={"rating": 5})).status_code == 422
    other = await login(client, STUDENT2)
    assert (await client.put(url, headers=other, json={"rating": 1})).status_code == 404
    question_url = f"/api/tutor/messages/{history['messages'][0]['id']}/rating"
    assert (await client.put(question_url, headers=headers, json={"rating": 1})).status_code == 404


async def test_the_submission_links_the_transcript(client, llm):
    session, headers = await start(client)
    chat = await open_chat(client, session, headers)
    result = (
        await client.post(f"/api/sessions/{session['id']}/submission", headers=headers, json={})
    ).json()
    assert result["tutor_conversation_id"] == chat["id"]
