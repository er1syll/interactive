"""Courses, modules, the twin catalog, labs and their tasks."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base

from .columns import CreatedAt, UUIDPk
from .enums import LabMode, LabStatus, Locale, TaskType, pg_enum


class Course(Base):
    __tablename__ = "courses"

    id: Mapped[UUIDPk]
    code: Mapped[str] = mapped_column(String(20), unique=True)
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str | None] = mapped_column(Text)
    owner_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    language: Mapped[Locale] = mapped_column(
        pg_enum(Locale, "ui_locale"), server_default=Locale.RU.value
    )
    is_published: Mapped[bool] = mapped_column(server_default=text("false"))
    created_at: Mapped[CreatedAt]


class Module(Base):
    __tablename__ = "modules"
    __table_args__ = (UniqueConstraint("course_id", "order_index"),)

    id: Mapped[UUIDPk]
    course_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("courses.id", ondelete="CASCADE"))
    title: Mapped[str] = mapped_column(String(200))
    order_index: Mapped[int]


class TwinModelRecord(Base):
    """Catalog row for an engine ``TwinModel`` class (the class is the source of truth)."""

    __tablename__ = "twin_models"
    __table_args__ = (UniqueConstraint("key", "version"),)

    id: Mapped[UUIDPk]
    key: Mapped[str] = mapped_column(String(50))
    version: Mapped[str] = mapped_column(String(20))
    name: Mapped[str] = mapped_column(String(100))
    domain: Mapped[str] = mapped_column(String(30))
    description_md: Mapped[str | None] = mapped_column(Text)
    param_schema: Mapped[dict[str, Any]]
    signal_schema: Mapped[list[dict[str, str]]] = mapped_column(JSONB)
    input_schema: Mapped[list[dict[str, str]]] = mapped_column(JSONB)
    default_params: Mapped[dict[str, Any]]
    supports_hardware: Mapped[bool] = mapped_column(server_default=text("false"))
    scene_key: Mapped[str] = mapped_column(String(50))
    is_active: Mapped[bool] = mapped_column(server_default=text("true"))


class Lab(Base):
    __tablename__ = "labs"
    __table_args__ = (UniqueConstraint("module_id", "slug"),)

    id: Mapped[UUIDPk]
    module_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("modules.id", ondelete="CASCADE"), index=True
    )
    twin_model_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("twin_models.id", ondelete="RESTRICT"), index=True
    )
    slug: Mapped[str] = mapped_column(String(80))
    title: Mapped[str] = mapped_column(String(200))
    objectives_md: Mapped[str] = mapped_column(Text)
    instructions_md: Mapped[str] = mapped_column(Text)
    mode: Mapped[LabMode] = mapped_column(
        pg_enum(LabMode, "lab_mode"), server_default=LabMode.SIMULATION.value
    )
    variant_rules: Mapped[dict[str, Any]] = mapped_column(server_default=text("'{}'::jsonb"))
    fixed_params: Mapped[dict[str, Any]] = mapped_column(server_default=text("'{}'::jsonb"))
    time_limit_min: Mapped[int | None]
    ai_generated: Mapped[bool] = mapped_column(server_default=text("false"))
    status: Mapped[LabStatus] = mapped_column(
        pg_enum(LabStatus, "lab_status"), server_default=LabStatus.DRAFT.value
    )
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    created_at: Mapped[CreatedAt]

    tasks: Mapped[list[LabTask]] = relationship(
        order_by="LabTask.order_index", cascade="all, delete-orphan", lazy="selectin"
    )


class LabTask(Base):
    __tablename__ = "lab_tasks"
    __table_args__ = (
        UniqueConstraint("lab_id", "order_index"),
        CheckConstraint("type <> 'numeric' OR answer_expr IS NOT NULL", name="numeric_has_expr"),
        CheckConstraint(
            "type <> 'choice' OR (choices IS NOT NULL AND correct_choice IS NOT NULL)",
            name="choice_has_answer",
        ),
        CheckConstraint("type <> 'goal' OR goal_spec IS NOT NULL", name="goal_has_spec"),
    )

    id: Mapped[UUIDPk]
    lab_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("labs.id", ondelete="CASCADE"))
    order_index: Mapped[int]
    type: Mapped[TaskType] = mapped_column(pg_enum(TaskType, "task_type"))
    prompt_md: Mapped[str] = mapped_column(Text)
    answer_expr: Mapped[str | None] = mapped_column(String(500))
    tolerance_pct: Mapped[float | None]
    choices: Mapped[list[str] | None] = mapped_column(JSONB)
    correct_choice: Mapped[int | None]
    goal_spec: Mapped[dict[str, Any] | None]
    rubric: Mapped[dict[str, Any] | None]
    points: Mapped[float] = mapped_column(server_default=text("1"))
