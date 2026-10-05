"""Enumerations stored as PostgreSQL enum types (docs/04_erd.md)."""

from __future__ import annotations

from enum import StrEnum

from sqlalchemy import Enum as SAEnum

from app.core.security import Role

__all__ = [
    "ActorType",
    "ControlKind",
    "DocumentStatus",
    "LabMode",
    "LabStatus",
    "Locale",
    "Role",
    "RunStatus",
    "SessionMode",
    "SessionStatus",
    "SubmissionStatus",
    "TaskType",
    "TelemetrySource",
    "TutorMode",
    "TutorRole",
    "pg_enum",
]


class Locale(StrEnum):
    RU = "ru"
    KK = "kk"
    EN = "en"


class LabMode(StrEnum):
    SIMULATION = "simulation"
    HARDWARE = "hardware"
    ANY = "any"


class LabStatus(StrEnum):
    DRAFT = "draft"
    PUBLISHED = "published"
    ARCHIVED = "archived"


class TaskType(StrEnum):
    NUMERIC = "numeric"
    CHOICE = "choice"
    TEXT = "text"
    OBSERVATION = "observation"
    GOAL = "goal"


class TutorMode(StrEnum):
    OFF = "off"
    HINTS = "hints"
    FULL = "full"


class TutorRole(StrEnum):
    USER = "user"
    ASSISTANT = "assistant"
    TOOL = "tool"


class SessionMode(StrEnum):
    SIMULATION = "simulation"
    HARDWARE = "hardware"


class SessionStatus(StrEnum):
    ACTIVE = "active"
    SUBMITTED = "submitted"
    GRADED = "graded"
    REVIEWED = "reviewed"
    ABANDONED = "abandoned"


class RunStatus(StrEnum):
    RUNNING = "running"
    PAUSED = "paused"
    STOPPED = "stopped"
    FAILED = "failed"


class TelemetrySource(StrEnum):
    SIM = "sim"
    DEVICE = "device"


class ActorType(StrEnum):
    STUDENT = "student"
    TEACHER = "teacher"
    TUTOR = "tutor"
    SYSTEM = "system"


class ControlKind(StrEnum):
    START = "start"
    PAUSE = "pause"
    RESUME = "resume"
    RESET = "reset"
    STOP = "stop"
    SET_PARAM = "set_param"
    SET_INPUT = "set_input"
    INJECT_FAULT = "inject_fault"
    DEVICE_CMD = "device_cmd"


class DocumentStatus(StrEnum):
    UPLOADED = "uploaded"
    PROCESSING = "processing"
    READY = "ready"
    FAILED = "failed"


class SubmissionStatus(StrEnum):
    AUTO_GRADED = "auto_graded"
    AI_GRADED = "ai_graded"
    REVIEWED = "reviewed"
    RETURNED = "returned"


def pg_enum(enum_cls: type[StrEnum], name: str) -> SAEnum:
    """Postgres enum type that stores the lower-case values, not the member names."""
    return SAEnum(
        enum_cls,
        name=name,
        values_callable=lambda members: [m.value for m in members],
        validate_strings=True,
    )
