"""Idempotent seeding: twin catalog, lab content and (in development) demo users.

Running it twice changes nothing the second time. Rows are matched by natural
keys (twin key + version, email, group name, course code, module order,
lab slug, task order, lab + group for assignments), then created or updated.
Demo users' passwords are only set when a user is created (or with
``reset_passwords``), so re-running never locks anyone out. The password
source is only asked when a password is actually needed.
"""

from __future__ import annotations

import inspect
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ValidationError
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession
from twinlab_engine import MODELS, TwinModel

from app.assessment.expressions import ExpressionError, evaluate
from app.core.db import Base
from app.core.security import hash_password
from app.labs.rules import ChoiceRule, VariantRules, VariantRulesError, parse_variant_rules
from app.models import (
    Assignment,
    Course,
    Group,
    GroupMember,
    Lab,
    LabTask,
    Module,
    TwinModelRecord,
    User,
)

from .schemas import DemoFile, LabFile, LabIn

MIN_PASSWORD_LENGTH = 8

PasswordSource = str | Callable[[], str]
"""The demo password itself, or a function that provides it on first use."""


class SeedError(Exception):
    """Seed data is invalid or the requested operation is not allowed."""


@dataclass
class SeedReport:
    created: Counter[str] = field(default_factory=Counter)
    updated: Counter[str] = field(default_factory=Counter)
    warnings: list[str] = field(default_factory=list)

    def summary(self) -> str:
        kinds = sorted(set(self.created) | set(self.updated))
        lines = [
            f"  {kind:<14} {self.created[kind]:>3} created  {self.updated[kind]:>3} updated"
            for kind in kinds
        ]
        lines += [f"  ! {warning}" for warning in self.warnings]
        return "\n".join(["Seed finished:", *lines]) if lines else "Seed finished: nothing to do"


class _DemoPassword:
    def __init__(self, source: PasswordSource) -> None:
        self._source = source
        self._value: str | None = None
        if isinstance(source, str):
            self._value = self._checked(source)

    @staticmethod
    def _checked(value: str) -> str:
        if len(value) < MIN_PASSWORD_LENGTH:
            raise SeedError(f"demo users need a password of {MIN_PASSWORD_LENGTH}+ characters")
        return value

    def hash(self) -> str:
        """A fresh argon2 hash (own salt) of the password, asking the source if needed."""
        if self._value is None:
            source = self._source
            self._value = self._checked(source if isinstance(source, str) else source())
        return hash_password(self._value)


def _assign(obj: Any, **values: Any) -> bool:
    """Set attributes that differ; True if anything changed."""
    changed = False
    for name, value in values.items():
        if getattr(obj, name) != value:
            setattr(obj, name, value)
            changed = True
    return changed


def _load_yaml[T: BaseModel](path: Path, schema: type[T]) -> T:
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        return schema.model_validate(data)
    except (OSError, yaml.YAMLError, ValidationError) as exc:
        raise SeedError(f"{path.name}: {exc}") from None


# --- validation -----------------------------------------------------------------


def check_lab(lab: LabIn) -> tuple[type[TwinModel], VariantRules]:
    """Check a lab against its twin: params, variant rules and every answer expression.

    Expressions are evaluated at the base parameters and at each rule's extremes,
    so a typo or a formula that breaks for some students fails here, not in grading.
    """
    model_cls = MODELS.get(lab.twin)
    if model_cls is None:
        raise SeedError(f"lab {lab.slug}: unknown twin {lab.twin!r} (known: {sorted(MODELS)})")
    try:
        base = model_cls.validate_params(lab.fixed_params)
        rules = parse_variant_rules(lab.variant_rules, model_cls)
    except (ValueError, VariantRulesError) as exc:
        raise SeedError(f"lab {lab.slug}: {exc}") from None

    samples = [base]
    for name, rule in rules.params.items():
        values = rule.choices if isinstance(rule, ChoiceRule) else [rule.min, rule.max]
        samples += [{**base, name: value} for value in values]

    model = model_cls()
    for number, task in enumerate(lab.tasks, start=1):
        if task.answer_expr is None:
            continue
        for params in samples:
            env = model.answers_env(model_cls.validate_params(params))
            try:
                evaluate(task.answer_expr, env)
            except ExpressionError as exc:
                raise SeedError(
                    f"lab {lab.slug}, task {number} ({task.answer_expr!r}): {exc}"
                ) from None
    return model_cls, rules


# --- steps ----------------------------------------------------------------------


async def seed_twin_models(session: AsyncSession, report: SeedReport) -> None:
    for key, model_cls in sorted(MODELS.items()):
        values = {
            "name": model_cls.name,
            "domain": model_cls.domain,
            "description_md": inspect.getdoc(inspect.getmodule(model_cls)),
            "param_schema": model_cls.param_schema,
            "signal_schema": [vars(s) for s in model_cls.signals],
            "input_schema": [vars(s) for s in model_cls.inputs],
            "default_params": model_cls.default_params(),
            "supports_hardware": model_cls.supports_hardware,
            "scene_key": key,
        }
        row = await session.scalar(
            select(TwinModelRecord).where(
                TwinModelRecord.key == key, TwinModelRecord.version == model_cls.version
            )
        )
        if row is None:
            session.add(TwinModelRecord(key=key, version=model_cls.version, **values))
            report.created["twin_model"] += 1
        elif _assign(row, **values):
            report.updated["twin_model"] += 1


async def seed_demo_people(
    session: AsyncSession,
    demo: DemoFile,
    password: _DemoPassword,
    report: SeedReport,
    *,
    reset_passwords: bool = False,
) -> None:
    users: dict[str, User] = {}
    for user_in in demo.users:
        email = user_in.email.strip().lower()
        user = await session.scalar(select(User).where(User.email == email))
        if user is None:
            user = User(
                email=email,
                full_name=user_in.full_name,
                role=user_in.role,
                password_hash=password.hash(),
            )
            session.add(user)
            report.created["user"] += 1
        else:
            changed = _assign(user, full_name=user_in.full_name, role=user_in.role)
            if reset_passwords:
                user.password_hash = password.hash()
                changed = True
            if changed:
                report.updated["user"] += 1
        users[email] = user
    await session.flush()

    for group_in in demo.groups:
        group = await session.scalar(select(Group).where(Group.name == group_in.name))
        if group is None:
            group = Group(name=group_in.name, year=group_in.year)
            session.add(group)
            await session.flush()
            report.created["group"] += 1
        elif _assign(group, year=group_in.year):
            report.updated["group"] += 1

        for email in group_in.students:
            student = users.get(email.strip().lower())
            if student is None:
                raise SeedError(f"group {group_in.name}: {email} is not in the users list")
            member = await session.get(GroupMember, (group.id, student.id))
            if member is None:
                session.add(GroupMember(group_id=group.id, user_id=student.id))
                report.created["group_member"] += 1
    await session.flush()


async def seed_lab_file(session: AsyncSession, path: Path, report: SeedReport) -> None:
    data = _load_yaml(path, LabFile)
    model_cls, rules = check_lab(data.lab)

    owner_id = None
    if data.course.owner:
        owner = await session.scalar(
            select(User).where(User.email == data.course.owner.strip().lower())
        )
        if owner is None:
            report.warnings.append(f"{path.name}: owner {data.course.owner} not found, left empty")
        else:
            owner_id = owner.id

    course = await session.scalar(select(Course).where(Course.code == data.course.code))
    course_values = {
        "title": data.course.title,
        "description": data.course.description,
        "language": data.course.language,
        "is_published": True,
    }
    if course is None:
        course = Course(code=data.course.code, owner_id=owner_id, **course_values)
        session.add(course)
        await session.flush()
        report.created["course"] += 1
    else:
        changed = _assign(course, **course_values)
        if owner_id is not None:
            changed = _assign(course, owner_id=owner_id) or changed
        if changed:
            report.updated["course"] += 1

    module = await session.scalar(
        select(Module).where(Module.course_id == course.id, Module.order_index == data.module.order)
    )
    if module is None:
        module = Module(course_id=course.id, order_index=data.module.order, title=data.module.title)
        session.add(module)
        await session.flush()
        report.created["module"] += 1
    elif _assign(module, title=data.module.title):
        report.updated["module"] += 1

    twin = await session.scalar(
        select(TwinModelRecord).where(
            TwinModelRecord.key == model_cls.key, TwinModelRecord.version == model_cls.version
        )
    )
    if twin is None:
        raise SeedError(f"twin {model_cls.key} is missing from the catalog")

    lab_in = data.lab
    lab_values = {
        "twin_model_id": twin.id,
        "title": lab_in.title,
        "objectives_md": lab_in.objectives_md,
        "instructions_md": lab_in.instructions_md,
        "mode": lab_in.mode,
        "variant_rules": rules.to_json(),
        "fixed_params": lab_in.fixed_params,
        "time_limit_min": lab_in.time_limit_min,
        "status": lab_in.status,
    }
    lab = await session.scalar(
        select(Lab).where(Lab.module_id == module.id, Lab.slug == lab_in.slug)
    )
    if lab is None:
        lab = Lab(module_id=module.id, slug=lab_in.slug, created_by=owner_id, **lab_values)
        session.add(lab)
        report.created["lab"] += 1
        existing_tasks: list[LabTask] = []
    else:
        if _assign(lab, **lab_values):
            report.updated["lab"] += 1
        existing_tasks = list(lab.tasks)

    for index, task_in in enumerate(lab_in.tasks, start=1):
        task_values = task_in.model_dump()
        if index <= len(existing_tasks):
            if _assign(existing_tasks[index - 1], **task_values):
                report.updated["lab_task"] += 1
        else:
            lab.tasks.append(LabTask(order_index=index, **task_values))
            report.created["lab_task"] += 1
    if len(existing_tasks) > len(lab_in.tasks):
        removed = len(existing_tasks) - len(lab_in.tasks)
        del lab.tasks[len(lab_in.tasks) :]
        report.warnings.append(f"lab {lab_in.slug}: removed {removed} task(s) and their answers")
    await session.flush()


async def seed_assignments(session: AsyncSession, demo: DemoFile, report: SeedReport) -> None:
    now = datetime.now(UTC)
    for item in demo.assignments:
        course_code, slug = item.lab.split("/")
        labs = (
            await session.scalars(
                select(Lab)
                .join(Module, Lab.module_id == Module.id)
                .join(Course, Module.course_id == Course.id)
                .where(Course.code == course_code, Lab.slug == slug)
            )
        ).all()
        if len(labs) != 1:
            found = "not found" if not labs else "ambiguous"
            raise SeedError(f"assignment: lab {item.lab} {found}")
        group = await session.scalar(select(Group).where(Group.name == item.group))
        if group is None:
            raise SeedError(f"assignment: group {item.group} not found")
        assigned_by = None
        if item.assigned_by:
            assigned_by = await session.scalar(
                select(User.id).where(User.email == item.assigned_by.strip().lower())
            )

        values = {"tutor_mode": item.tutor_mode, "max_attempts": item.max_attempts}
        assignment = await session.scalar(
            select(Assignment).where(
                Assignment.lab_id == labs[0].id, Assignment.group_id == group.id
            )
        )
        if assignment is None:
            session.add(
                Assignment(
                    lab_id=labs[0].id,
                    group_id=group.id,
                    assigned_by=assigned_by,
                    opens_at=now + timedelta(days=item.opens_in_days),
                    due_at=now + timedelta(days=item.due_in_days),
                    **values,
                )
            )
            report.created["assignment"] += 1
        elif _assign(assignment, **values):
            report.updated["assignment"] += 1
    await session.flush()


async def reset_database(session: AsyncSession) -> None:
    tables = ", ".join(table.name for table in Base.metadata.sorted_tables)
    await session.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))


async def run_seed(
    session: AsyncSession,
    *,
    data_dir: Path,
    app_env: str,
    demo: bool,
    password: PasswordSource | None = None,
    reset: bool = False,
    reset_passwords: bool = False,
) -> SeedReport:
    """Seed everything in one transaction. The caller commits."""
    if reset and app_env == "production":
        raise SeedError("--reset deletes all data and is refused in production")
    demo_data = None
    demo_password = None
    if demo:
        if password is None:
            raise SeedError("demo users need a password")
        demo_password = _DemoPassword(password)
        demo_data = _load_yaml(data_dir / "demo.yaml", DemoFile)

    lab_files = sorted((data_dir / "labs").glob("*.yaml"))
    for path in lab_files:  # validate everything before touching the database
        check_lab(_load_yaml(path, LabFile).lab)

    report = SeedReport()
    if reset:
        await reset_database(session)
    await seed_twin_models(session, report)
    await session.flush()
    if demo_data is not None and demo_password is not None:
        await seed_demo_people(
            session, demo_data, demo_password, report, reset_passwords=reset_passwords
        )
    for path in lab_files:
        await seed_lab_file(session, path, report)
    if demo_data is not None:
        await seed_assignments(session, demo_data, report)
    return report
