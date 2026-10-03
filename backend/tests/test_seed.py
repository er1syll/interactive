"""Seed loader against the test database: content, idempotency, safety checks."""

import shutil
from pathlib import Path

import pytest
import yaml
from sqlalchemy import func, select, text

from app.core.config import Settings
from app.core.db import SessionLocal
from app.core.security import verify_password
from app.models import Assignment, Group, GroupMember, Lab, LabTask, TwinModelRecord, User
from app.models.enums import Role, TaskType
from app.seed import DATA_DIR, SeedError, run_seed
from app.seed.__main__ import resolve_password

PASSWORD = "test-seed-password"


async def seed(**kwargs):
    options = {"data_dir": DATA_DIR, "app_env": "test", "demo": True, "password": PASSWORD}
    options.update(kwargs)
    async with SessionLocal() as session:
        report = await run_seed(session, **options)
        await session.commit()
    return report


async def count(model) -> int:
    async with SessionLocal() as session:
        return await session.scalar(select(func.count()).select_from(model))


async def test_seed_creates_lab1_and_demo_people():
    await seed(reset=True)

    assert await count(User) == 5
    assert await count(Group) == 1
    assert await count(GroupMember) == 3
    assert await count(Assignment) == 1

    async with SessionLocal() as session:
        lab = await session.scalar(select(Lab).where(Lab.slug == "pendulum-period"))
        assert lab is not None
        assert [t.type for t in lab.tasks] == [
            TaskType.NUMERIC,
            TaskType.NUMERIC,
            TaskType.NUMERIC,
            TaskType.CHOICE,
        ]
        assert lab.variant_rules["locked"] == ["L", "g"]

        twin = await session.scalar(
            select(TwinModelRecord).where(TwinModelRecord.key == "pendulum")
        )
        assert twin is not None
        assert twin.param_schema["properties"]["L"]["maximum"] == 2.0
        assert [s["name"] for s in twin.signal_schema] == ["theta", "omega", "Ek", "Ep", "E"]

        teacher = await session.scalar(select(User).where(User.email == "teacher@example.com"))
        assert teacher is not None
        assert teacher.role is Role.TEACHER
        assert verify_password(teacher.password_hash, PASSWORD)


async def test_second_run_changes_nothing():
    await seed(reset=True)
    report = await seed()
    assert sum(report.created.values()) == 0
    assert sum(report.updated.values()) == 0


async def test_rerun_keeps_passwords_unless_asked():
    await seed(reset=True)
    await seed(password="another-password")
    async with SessionLocal() as session:
        user = await session.scalar(select(User).where(User.email == "student1@example.com"))
        assert verify_password(user.password_hash, PASSWORD)

    await seed(password="another-password", reset_passwords=True)
    async with SessionLocal() as session:
        user = await session.scalar(select(User).where(User.email == "student1@example.com"))
        assert verify_password(user.password_hash, "another-password")


async def test_without_demo_only_content_is_loaded():
    await seed(reset=True, demo=False, password=None)
    assert await count(User) == 0
    assert await count(Lab) == 1
    assert await count(LabTask) == 4


async def test_reset_refused_in_production():
    with pytest.raises(SeedError, match="refused in production"):
        await seed(app_env="production", reset=True)


async def test_demo_needs_a_real_password():
    with pytest.raises(SeedError, match="password"):
        await seed(password="short")


def _copy_data(tmp_path: Path) -> Path:
    shutil.copytree(DATA_DIR, tmp_path / "data")
    return tmp_path / "data"


def _edit_lab(data_dir: Path, edit) -> None:
    path = data_dir / "labs" / "pendulum_period.yaml"
    content = yaml.safe_load(path.read_text(encoding="utf-8"))
    edit(content["lab"])
    path.write_text(yaml.safe_dump(content, allow_unicode=True), encoding="utf-8")


@pytest.mark.parametrize(
    ("edit", "message"),
    [
        (lambda lab: lab["tasks"][0].update(answer_expr="T_exactt"), "unknown name"),
        (lambda lab: lab.update(twin="no_such_twin"), "unknown twin"),
        (lambda lab: lab["variant_rules"].update(L={"min": 0.5, "max": 9}), "outside"),
        (lambda lab: lab.update(fixed_params={"b": -1}), "outside"),
        (lambda lab: lab["tasks"][3].update(correct_choice=7), "correct_choice"),
    ],
)
async def test_invalid_lab_file_is_rejected_before_writing(tmp_path, edit, message):
    await seed(reset=True)
    data_dir = _copy_data(tmp_path)
    _edit_lab(data_dir, edit)

    with pytest.raises(SeedError, match=message):
        await seed(data_dir=data_dir)
    async with SessionLocal() as session:  # nothing half-written
        assert await session.scalar(text("select count(*) from lab_tasks")) == 4


def test_resolve_password_prefers_settings(tmp_path):
    settings = Settings(app_env="development", seed_password="from-settings-123")
    assert resolve_password(settings, tmp_path / ".env.seed") == ("from-settings-123", None)
    assert not (tmp_path / ".env.seed").exists()


def test_resolve_password_generates_and_saves_in_development(tmp_path):
    env_file = tmp_path / ".env.seed"
    password, note = resolve_password(Settings(app_env="development", seed_password=None), env_file)
    assert len(password) >= 12
    assert note is not None
    assert env_file.read_text() == f"SEED_PASSWORD={password}\n"
    assert env_file.stat().st_mode & 0o777 == 0o600


def test_resolve_password_required_in_production(tmp_path):
    settings = Settings(app_env="production", jwt_secret="x" * 32, seed_password=None)
    with pytest.raises(SeedError):
        resolve_password(settings, tmp_path / ".env.seed")


async def test_password_source_only_asked_when_a_user_is_created():
    calls = []

    def provider() -> str:
        calls.append(1)
        return PASSWORD

    await seed(reset=True, password=provider)
    assert len(calls) == 1  # five users created, asked once

    await seed(password=provider)
    assert len(calls) == 1  # everyone exists: not asked again
