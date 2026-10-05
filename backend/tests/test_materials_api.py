import asyncio
import json

import pytest
from conftest import ADMIN, STUDENT1, TEACHER, demo_assignment_id, login

from app.core.config import get_settings
from app.core.db import SessionLocal
from app.llm.embeddings import HashEmbedder
from app.llm.fake import FakeLLM, FakeRound
from app.main import app
from app.models import TutorMessage
from app.rag.search import keyword_query, search

pytestmark = pytest.mark.usefixtures("clean")

PENDULUM_NOTES = """# Математический маятник

Период малых колебаний математического маятника не зависит от массы груза
и от амплитуды: это свойство называют изохронностью.

## Затухание

Сила сопротивления воздуха уменьшает амплитуду колебаний со временем.
"""

THERMO_NOTES = """# Теплопроводность

Закон Фурье связывает поток тепла с градиентом температуры в стенке.
"""


async def course_id(client, headers) -> str:
    courses = (await client.get("/api/courses", headers=headers)).json()
    return courses[0]["id"]


async def upload(client, headers, course, name, content: bytes, title=None):
    data = {"title": title} if title else {}
    return await client.post(
        f"/api/courses/{course}/documents",
        headers=headers,
        files={"file": (name, content)},
        data=data,
    )


async def wait_processed(client, headers, course) -> list[dict]:
    for _ in range(200):  # up to ~10 s
        documents = (await client.get(f"/api/courses/{course}/documents", headers=headers)).json()
        if all(d["status"] in ("ready", "failed") for d in documents):
            return documents
        await asyncio.sleep(0.05)
    raise AssertionError("documents were not processed in time")


async def test_teacher_uploads_and_the_file_is_indexed(client):
    teacher = await login(client, TEACHER)
    course = await course_id(client, teacher)

    response = await upload(
        client, teacher, course, "pendulum.md", PENDULUM_NOTES.encode(), title="Лекция 3"
    )

    assert response.status_code == 202, response.text
    created = response.json()
    assert created["status"] in ("uploaded", "processing", "ready")
    assert created["title"] == "Лекция 3" and created["filename"] == "pendulum.md"
    (document,) = await wait_processed(client, teacher, course)
    assert document["status"] == "ready"
    assert document["chunks"] == 2  # one per section
    assert document["language"] == "ru"
    assert document["needs_reindex"] is False

    file = await client.get(f"/api/documents/{document['id']}/file", headers=teacher)
    assert file.status_code == 200
    assert file.content.decode() == PENDULUM_NOTES
    assert file.headers["content-type"].startswith("text/markdown")
    assert file.headers["content-disposition"].startswith("inline")

    courses = (await client.get("/api/courses", headers=teacher)).json()
    assert courses[0]["role"] == "teacher" and courses[0]["documents"] == 1


async def test_students_read_ready_materials_but_cannot_manage_them(client):
    teacher = await login(client, TEACHER)
    course = await course_id(client, teacher)
    await upload(client, teacher, course, "notes.md", PENDULUM_NOTES.encode())
    (document,) = await wait_processed(client, teacher, course)
    await upload(client, teacher, course, "broken.pdf", b"%PDF-1.4 garbage")
    await wait_processed(client, teacher, course)
    student = await login(client, STUDENT1)

    listed = (await client.get(f"/api/courses/{course}/documents", headers=student)).json()
    courses = (await client.get("/api/courses", headers=student)).json()
    file = await client.get(f"/api/documents/{document['id']}/file", headers=student)
    uploaded = await upload(client, student, course, "mine.md", b"# x\n\ny")
    deleted = await client.delete(f"/api/documents/{document['id']}", headers=student)

    assert [d["id"] for d in listed] == [document["id"]]  # the failed one is hidden
    assert courses[0]["role"] == "student" and courses[0]["documents"] == 1
    assert file.status_code == 200
    assert uploaded.status_code == 403
    assert deleted.status_code == 404


async def test_broken_files_fail_with_a_reason(client):
    teacher = await login(client, TEACHER)
    course = await course_id(client, teacher)
    await upload(client, teacher, course, "scan.pdf", b"%PDF-1.4 not really")
    await upload(client, teacher, course, "empty.md", b"   \n\n  ")

    documents = await wait_processed(client, teacher, course)

    assert [d["status"] for d in documents] == ["failed", "failed"]
    assert "PDF" in documents[0]["error"]
    assert "no text" in documents[1]["error"]


@pytest.mark.parametrize(
    ("name", "content", "status"),
    [
        ("slides.pptx", b"PK...", 415),
        ("fake.pdf", b"hello", 415),
        ("fake.docx", b"%PDF-1.4", 415),
        ("empty.md", b"", 422),
    ],
)
async def test_upload_checks(client, name, content, status):
    teacher = await login(client, TEACHER)
    course = await course_id(client, teacher)
    response = await upload(client, teacher, course, name, content)
    assert response.status_code == status
    assert (await client.get(f"/api/courses/{course}/documents", headers=teacher)).json() == []


async def test_upload_size_limit(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "max_upload_mb", 1)
    teacher = await login(client, TEACHER)
    course = await course_id(client, teacher)
    response = await upload(client, teacher, course, "big.txt", b"a " * 700_000)
    assert response.status_code == 413


async def test_reprocess_and_delete(client):
    admin = await login(client, ADMIN)
    course = await course_id(client, admin)
    await upload(client, admin, course, "notes.md", PENDULUM_NOTES.encode())
    (document,) = await wait_processed(client, admin, course)

    again = await client.post(f"/api/documents/{document['id']}/reprocess", headers=admin)
    assert again.status_code == 202
    (document,) = await wait_processed(client, admin, course)
    assert document["status"] == "ready" and document["chunks"] == 2

    deleted = await client.delete(f"/api/documents/{document['id']}", headers=admin)
    assert deleted.status_code == 204
    assert (await client.get(f"/api/courses/{course}/documents", headers=admin)).json() == []
    file = await client.get(f"/api/documents/{document['id']}/file", headers=admin)
    assert file.status_code == 404


def test_keyword_query_ors_words_with_prefixes():
    assert keyword_query("Почему период маятника? Как же так") == (
        "почему | период | маятни:* | как | так"
    )
    assert keyword_query("?! a b") == ""


async def test_hybrid_search_finds_the_matching_section(client):
    teacher = await login(client, TEACHER)
    course = await course_id(client, teacher)
    await upload(client, teacher, course, "pendulum.md", PENDULUM_NOTES.encode(), title="Маятник")
    await upload(client, teacher, course, "heat.md", THERMO_NOTES.encode(), title="Тепло")
    await wait_processed(client, teacher, course)

    async with SessionLocal() as db:
        hits = await search(db, HashEmbedder(), course, "Зависит ли период от массы груза?", 3)
        heat = await search(db, HashEmbedder(), course, "закон Фурье для теплового потока", 3)

    assert hits[0].title == "Маятник"
    assert "изохронностью" in hits[0].content
    assert hits[0].heading == "Математический маятник"
    assert heat[0].title == "Тепло"


@pytest.fixture
def llm():
    original = app.state.llm
    fake = FakeLLM()
    app.state.llm = fake
    yield fake
    app.state.llm = original


def sse_events(body: str) -> list[tuple[str, dict]]:
    events = []
    for block in body.strip().split("\n\n"):
        fields = dict(line.split(": ", 1) for line in block.split("\n"))
        events.append((fields["event"], json.loads(fields["data"])))
    return events


async def test_tutor_cites_the_course_materials(client, llm):
    teacher = await login(client, TEACHER)
    course = await course_id(client, teacher)
    await upload(client, teacher, course, "pendulum.md", PENDULUM_NOTES.encode(), title="Лекция 3")
    await upload(client, teacher, course, "heat.md", THERMO_NOTES.encode(), title="Тепло")
    await wait_processed(client, teacher, course)
    llm.script = [
        [
            FakeRound("", [("search_course_materials", {"query": "закон Фурье"})]),
            FakeRound("Период не зависит от массы [1]. См. также [2, 9]."),
        ]
    ]
    student = await login(client, STUDENT1)
    assignment = await demo_assignment_id(client, student)
    session = (await client.post(f"/api/assignments/{assignment}/sessions", headers=student)).json()
    chat = (
        await client.post(
            "/api/tutor/conversations", headers=student, json={"session_id": session["id"]}
        )
    ).json()
    assert chat["materials"] == 2

    response = await client.post(
        f"/api/tutor/conversations/{chat['id']}/messages",
        headers=student,
        json={"content": "Зависит ли период от массы груза?"},
    )

    events = sse_events(response.text)
    request = llm.requests[0]
    materials = next(m for m in request["messages"] if "<materials>" in m.content)
    assert materials.role == "developer"
    assert "[1] «Лекция 3»" in materials.content and "изохронностью" in materials.content
    assert "search_course_materials" in {tool.name for tool in request["tools"]}
    cited = [data for kind, data in events if kind == "citation"]
    assert [c["n"] for c in cited] == [1, 2]  # [9] was never given to the tutor
    assert cited[0]["title"] == "Лекция 3" and cited[0]["heading"] == "Математический маятник"

    history = (await client.get(f"/api/tutor/conversations/{chat['id']}", headers=student)).json()
    assert [c["n"] for c in history["messages"][-1]["citations"]] == [1, 2]
    async with SessionLocal() as db:
        saved = await db.get(TutorMessage, events[-1][1]["message_id"])
    retrieved = saved.citations["retrieved"]
    assert len(retrieved) >= 2 and retrieved[0]["n"] == 1
    tool_result = saved.tool_calls["calls"][0]["result"]
    assert tool_result["ok"] is True
    assert any("Фурье" in r["excerpt"] for r in tool_result["results"])


async def test_without_materials_the_tutor_gets_no_search_tool(client, llm):
    student = await login(client, STUDENT1)
    assignment = await demo_assignment_id(client, student)
    session = (await client.post(f"/api/assignments/{assignment}/sessions", headers=student)).json()
    chat = (
        await client.post(
            "/api/tutor/conversations", headers=student, json={"session_id": session["id"]}
        )
    ).json()
    await client.post(
        f"/api/tutor/conversations/{chat['id']}/messages", headers=student, json={"content": "?"}
    )
    request = llm.requests[0]
    assert chat["materials"] == 0
    assert "search_course_materials" not in {tool.name for tool in request["tools"]}
    assert not any("<materials>" in m.content for m in request["messages"])
