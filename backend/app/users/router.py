"""GET /api/me."""

from __future__ import annotations

from fastapi import APIRouter
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import CurrentUser, SessionDep
from app.models import Group, GroupMember, User

from .schemas import GroupOut, MeOut

router = APIRouter(prefix="/api", tags=["users"])


async def build_me(session: AsyncSession, user: User) -> MeOut:
    groups = await session.scalars(
        select(Group)
        .join(GroupMember, GroupMember.group_id == Group.id)
        .where(GroupMember.user_id == user.id)
        .order_by(Group.name)
    )
    return MeOut(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        role=user.role,
        locale=user.locale,
        groups=[GroupOut.model_validate(g) for g in groups],
    )


@router.get("/me", response_model=MeOut)
async def me(user: CurrentUser, session: SessionDep) -> MeOut:
    return await build_me(session, user)
