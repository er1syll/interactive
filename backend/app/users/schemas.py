from __future__ import annotations

import uuid

from pydantic import BaseModel, ConfigDict

from app.models.enums import Locale, Role


class GroupOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str


class UserBrief(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    full_name: str
    email: str


class MeOut(BaseModel):
    id: uuid.UUID
    email: str
    full_name: str
    role: Role
    locale: Locale
    groups: list[GroupOut]
