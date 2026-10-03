from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

import app.health


async def test_health_ok(client):
    response = await client.get("/api/health")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["db"] == "ok"
    # Enabled by migration 0001.
    assert body["extensions"]["timescaledb"]
    assert body["extensions"]["vector"]
    assert "pendulum" in body["twin_models"]


async def test_health_degraded_when_database_unreachable(client, monkeypatch):
    dead = create_async_engine(
        "postgresql+asyncpg://nobody:nothing@127.0.0.1:1/none",
        poolclass=NullPool,
        connect_args={"timeout": 2},
    )
    monkeypatch.setattr(app.health, "SessionLocal", async_sessionmaker(dead))

    response = await client.get("/api/health")

    assert response.status_code == 503
    assert response.json()["status"] == "degraded"
    assert response.json()["db"] == "error"
    await dead.dispose()


async def test_openapi_served_under_api(client):
    response = await client.get("/api/openapi.json")
    assert response.status_code == 200
    assert "/api/health" in response.json()["paths"]
