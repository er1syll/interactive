"""The migrated database has the MVP tables and the telemetry hypertable."""

from sqlalchemy import text

from app.core.db import Base, SessionLocal

MVP_TABLES = {
    "users",
    "groups",
    "group_members",
    "courses",
    "modules",
    "twin_models",
    "labs",
    "lab_tasks",
    "assignments",
    "lab_variants",
    "lab_sessions",
    "twin_runs",
    "telemetry",
    "control_events",
    "submissions",
    "submission_answers",
}
TUTOR_TABLES = {"tutor_conversations", "tutor_messages", "documents", "document_chunks"}


async def test_all_mvp_tables_exist():
    async with SessionLocal() as session:
        rows = await session.execute(
            text("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")
        )
        tables = {name for (name,) in rows}
    assert MVP_TABLES | TUTOR_TABLES <= tables
    assert {t.name for t in Base.metadata.sorted_tables} == MVP_TABLES | TUTOR_TABLES


async def test_telemetry_is_a_hypertable():
    async with SessionLocal() as session:
        names = await session.scalars(
            text("SELECT hypertable_name FROM timescaledb_information.hypertables")
        )
        assert "telemetry" in set(names)
