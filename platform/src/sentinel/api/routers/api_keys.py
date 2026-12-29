"""API keys of connected applications (FR-03). The key itself is shown only once, on creation."""

import uuid
from datetime import datetime

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from sentinel.api.deps import AdminUser, SessionDep
from sentinel.auth import api_keys
from sentinel.db.models import ApiKey, utcnow

router = APIRouter(prefix="/api-keys", tags=["api keys"])


class ApiKeyOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    prefix: str
    service_scope: str | None
    created_at: datetime
    last_used_at: datetime | None
    revoked_at: datetime | None


class ApiKeyCreated(ApiKeyOut):
    key: str


class ApiKeyCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    # Sent to the collector as an HTTP header, hence the restricted characters.
    service_scope: str | None = Field(default=None, pattern=r"^[A-Za-z0-9._/-]{1,200}$")


@router.get("")
async def list_api_keys(_: AdminUser, session: SessionDep) -> list[ApiKeyOut]:
    keys = await session.scalars(select(ApiKey).order_by(ApiKey.created_at.desc()))
    return [ApiKeyOut.model_validate(key) for key in keys]


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_api_key(
    body: ApiKeyCreate, admin: AdminUser, session: SessionDep
) -> ApiKeyCreated:
    key, prefix, key_hash = api_keys.generate()
    record = ApiKey(
        name=body.name,
        prefix=prefix,
        key_hash=key_hash,
        service_scope=body.service_scope,
        created_by=admin.id,
    )
    session.add(record)
    await session.commit()
    return ApiKeyCreated(**ApiKeyOut.model_validate(record).model_dump(), key=key)


@router.delete("/{key_id}", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_api_key(key_id: uuid.UUID, _: AdminUser, session: SessionDep) -> None:
    record = await session.get(ApiKey, key_id)
    if record is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "API key not found")
    record.revoked_at = record.revoked_at or utcnow()
    await session.commit()
