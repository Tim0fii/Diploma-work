"""User administration (FR-03). Users are deactivated, never deleted, to keep the audit trail."""

import uuid
from datetime import datetime

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, ConfigDict, EmailStr, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from sentinel.api.deps import AdminUser, SessionDep
from sentinel.auth.passwords import hash_password
from sentinel.db.models import Role, User

router = APIRouter(prefix="/users", tags=["users"])


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    role: Role
    is_active: bool
    created_at: datetime
    last_login_at: datetime | None


class UserCreate(BaseModel):
    email: EmailStr
    password: str = Field(min_length=10, max_length=200)
    role: Role = Role.VIEWER


class UserUpdate(BaseModel):
    """Only given fields change. A new password or deactivation ends all sessions of the user."""

    role: Role | None = None
    is_active: bool | None = None
    password: str | None = Field(default=None, min_length=10, max_length=200)


@router.get("")
async def list_users(_: AdminUser, session: SessionDep) -> list[UserOut]:
    users = await session.scalars(select(User).order_by(User.created_at))
    return [UserOut.model_validate(user) for user in users]


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_user(body: UserCreate, _: AdminUser, session: SessionDep) -> UserOut:
    user = User(
        email=body.email.lower(), password_hash=await hash_password(body.password), role=body.role
    )
    session.add(user)
    try:
        await session.commit()
    except IntegrityError as error:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "A user with this e-mail already exists"
        ) from error
    return UserOut.model_validate(user)


@router.patch("/{user_id}")
async def update_user(
    user_id: uuid.UUID, body: UserUpdate, admin: AdminUser, session: SessionDep
) -> UserOut:
    user = await session.get(User, user_id)
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found")
    loses_admin = body.is_active is False or body.role not in (None, Role.ADMIN)
    if user.id == admin.id and loses_admin:
        # Guarantees that at least one active admin remains.
        raise HTTPException(
            status.HTTP_409_CONFLICT, "You cannot deactivate yourself or give up your admin role"
        )
    if body.role is not None:
        user.role = body.role
    if body.is_active is not None:
        user.is_active = body.is_active
    if body.password is not None:
        user.password_hash = await hash_password(body.password)
    if body.password is not None or body.is_active is False:
        user.token_version += 1
    await session.commit()
    return UserOut.model_validate(user)
