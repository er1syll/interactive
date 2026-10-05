"""API server for end-to-end tests and demos, on its own throwaway database.

Creates the ``twinlab_e2e`` database if needed, migrates it, reloads the demo data
(``seed --reset``) with a known test password and serves the API. The development
database and its demo password are never touched.

Run it from backend/ so it uses the backend's environment:

    uv run python ../scripts/e2e_server.py

Environment: E2E_DATABASE_URL, E2E_PASSWORD (demo users' password, default
``e2e-demo-password``), E2E_API_PORT (default 8001). Playwright starts it for
``npm run e2e`` (frontend/playwright.config.ts).
"""

from __future__ import annotations

import asyncio
import os
import subprocess
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
DATABASE_URL = os.environ.get(
    "E2E_DATABASE_URL", "postgresql+asyncpg://twinlab:twinlab@localhost:5433/twinlab_e2e"
)
PASSWORD = os.environ.get("E2E_PASSWORD", "e2e-demo-password")
PORT = int(os.environ.get("E2E_API_PORT", "8001"))

# Environment variables win over backend/.env and backend/.env.seed.
# LLM_PROVIDER=fake: E2E tests and demos never call the paid OpenAI API.
os.environ.update(
    DATABASE_URL=DATABASE_URL,
    SEED_PASSWORD=PASSWORD,
    APP_ENV="development",
    LLM_PROVIDER=os.environ.get("E2E_LLM_PROVIDER", "fake"),
    EMBEDDING_PROVIDER=os.environ.get("E2E_EMBEDDING_PROVIDER", "hash"),
    STORAGE_DIR=os.environ.get("E2E_STORAGE_DIR", str(BACKEND_DIR / "storage" / "e2e")),
)
sys.path.insert(0, str(BACKEND_DIR))


async def ensure_database() -> None:
    import asyncpg
    from sqlalchemy.engine import make_url

    url = make_url(DATABASE_URL)
    conn = await asyncpg.connect(
        user=url.username,
        password=url.password,
        host=url.host,
        port=url.port,
        database="postgres",
    )
    try:
        if not await conn.fetchval("SELECT 1 FROM pg_database WHERE datname = $1", url.database):
            await conn.execute(f'CREATE DATABASE "{url.database}"')
    finally:
        await conn.close()


def main() -> None:
    if not DATABASE_URL.rsplit("/", 1)[-1].startswith("twinlab_e2e"):
        sys.exit("refusing to reset a database whose name doesn't start with twinlab_e2e")
    asyncio.run(ensure_database())
    for args in (["alembic", "upgrade", "head"], ["app.seed", "--reset"]):
        subprocess.run([sys.executable, "-m", *args], cwd=BACKEND_DIR, check=True)

    import uvicorn

    uvicorn.run("app.main:app", host="127.0.0.1", port=PORT, app_dir=str(BACKEND_DIR))


if __name__ == "__main__":
    main()
