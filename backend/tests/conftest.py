"""Test setup: point the app at a separate test database and migrate it once per run.

Default URL matches docker-compose (port 5433). CI sets TEST_DATABASE_URL.
"""

import asyncio
import os
import tempfile
from collections.abc import AsyncIterator
from pathlib import Path

TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL", "postgresql+asyncpg://twinlab:twinlab@localhost:5433/twinlab_test"
)
# Must be set before anything imports app.core (settings and the engine are created on import).
os.environ["DATABASE_URL"] = TEST_DATABASE_URL
os.environ["APP_ENV"] = "test"
# Live runs: 10x faster simulation and a short disconnect grace, so tests take seconds.
os.environ["ENGINE_TIME_SCALE"] = "10"
os.environ["WS_DISCONNECT_GRACE_S"] = "0.5"
# Never call a paid LLM from tests, even if backend/.env has an API key.
os.environ["LLM_PROVIDER"] = "fake"
os.environ["EMBEDDING_PROVIDER"] = "hash"
os.environ["STORAGE_DIR"] = tempfile.mkdtemp(prefix="twinlab-test-storage-")

import asyncpg  # noqa: E402
import httpx  # noqa: E402
import pytest  # noqa: E402
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from sqlalchemy.engine import make_url  # noqa: E402

BACKEND_DIR = Path(__file__).resolve().parent.parent


async def _ensure_database(url: str) -> None:
    u = make_url(url)
    conn = await asyncpg.connect(
        user=u.username, password=u.password, host=u.host, port=u.port, database="postgres"
    )
    try:
        if not await conn.fetchval("SELECT 1 FROM pg_database WHERE datname = $1", u.database):
            await conn.execute(f'CREATE DATABASE "{u.database}"')
    finally:
        await conn.close()


@pytest.fixture(scope="session", autouse=True)
def migrated_database() -> None:
    asyncio.run(_ensure_database(TEST_DATABASE_URL))
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    cfg.attributes["database_url"] = TEST_DATABASE_URL
    command.upgrade(cfg, "head")


@pytest.fixture
async def client() -> AsyncIterator[httpx.AsyncClient]:
    from app.main import app

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


# --- demo data and helpers for API tests ------------------------------------------

DEMO_PASSWORD = "test-demo-password"
STUDENT1, STUDENT2, TEACHER, ADMIN = (
    "student1@example.com",
    "student2@example.com",
    "teacher@example.com",
    "admin@example.com",
)


async def _seed_demo() -> None:
    from app.core.db import SessionLocal
    from app.seed import DATA_DIR, run_seed

    async with SessionLocal() as session:
        await run_seed(
            session,
            data_dir=DATA_DIR,
            app_env="test",
            demo=True,
            password=DEMO_PASSWORD,
            reset=True,
        )
        await session.commit()


@pytest.fixture(scope="module")
def demo_db(migrated_database: None) -> None:
    """Fresh seed (Lab 1, demo users, assignment) once per test module."""
    asyncio.run(_seed_demo())


async def _reset_activity() -> None:
    from sqlalchemy import text

    from app.auth.router import login_limiter
    from app.core.db import SessionLocal
    from app.tutor.router import tutor_limiter

    async with SessionLocal() as session:
        await session.execute(
            text(
                "TRUNCATE document_chunks, documents, tutor_messages, tutor_conversations, "
                "submission_answers, submissions, "
                "control_events, telemetry, "
                "twin_runs, lab_sessions, lab_variants"
            )
        )
        await session.execute(
            text(
                "UPDATE assignments SET opens_at = now() - interval '1 day', "
                "due_at = now() + interval '30 days', max_attempts = 3, tutor_mode = 'hints'"
            )
        )
        await session.execute(text("DELETE FROM users WHERE email NOT LIKE '%@example.com'"))
        await session.execute(text("UPDATE users SET is_active = true"))
        await session.commit()
    login_limiter.reset()
    tutor_limiter.reset()


@pytest.fixture
async def clean(demo_db: None) -> AsyncIterator[None]:
    """Before each test: no sessions/runs, assignment open with 3 attempts, demo users only."""
    await _reset_activity()
    yield


@pytest.fixture
def clean_sync(demo_db: None) -> None:
    """``clean`` for synchronous tests (WebSocket tests use Starlette's TestClient)."""
    asyncio.run(_reset_activity())


async def login(
    client: httpx.AsyncClient, email: str, password: str = DEMO_PASSWORD
) -> dict[str, str]:
    """Authorization header for a user (logs in through the API)."""
    response = await client.post("/api/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


async def demo_assignment_id(client: httpx.AsyncClient, headers: dict[str, str]) -> str:
    response = await client.get("/api/assignments", headers=headers)
    assert response.status_code == 200, response.text
    return response.json()[0]["id"]
