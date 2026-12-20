"""Liveness endpoint (unauthenticated, used by Docker healthchecks and CI smoke tests)."""

from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel

from sentinel import __version__

router = APIRouter(tags=["health"])


class HealthResponse(BaseModel):
    status: Literal["ok"]
    version: str


@router.get("/healthz")
async def healthz() -> HealthResponse:
    return HealthResponse(status="ok", version=__version__)
