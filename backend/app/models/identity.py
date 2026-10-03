"""Users and academic groups."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import ForeignKey, String, text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base

from .columns import CreatedAt, UUIDPk
from .enums import Locale, Role, pg_enum


class User(Base):
    __tablename__ = "users"

    id: Mapped[UUIDPk]
    email: Mapped[str] = mapped_column(String(320), unique=True)
    """Stored lower-cased."""
    password_hash: Mapped[str] = mapped_column(String(255))
    full_name: Mapped[str] = mapped_column(String(200))
    role: Mapped[Role] = mapped_column(pg_enum(Role, "user_role"), index=True)
    locale: Mapped[Locale] = mapped_column(
        pg_enum(Locale, "ui_locale"), server_default=Locale.RU.value
    )
    is_active: Mapped[bool] = mapped_column(server_default=text("true"))
    last_login_at: Mapped[datetime | None]
    created_at: Mapped[CreatedAt]


class Group(Base):
    __tablename__ = "groups"

    id: Mapped[UUIDPk]
    name: Mapped[str] = mapped_column(String(50), unique=True)
    year: Mapped[int | None]
    created_at: Mapped[CreatedAt]


class GroupMember(Base):
    __tablename__ = "group_members"

    group_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("groups.id", ondelete="CASCADE"), primary_key=True
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    joined_at: Mapped[CreatedAt]
