"""Login, token refresh and logout (FR-01).

The access token goes to the client in the response body (kept in memory only). The refresh token is
an HttpOnly, SameSite=Strict cookie limited to these endpoints, so scripts cannot read it.
"""

from typing import Annotated, Literal

import structlog
from fastapi import APIRouter, Cookie, HTTPException, Request, Response, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import select

from sentinel.api.deps import CurrentUser, ResourcesDep, SessionDep
from sentinel.api.routers.users import UserOut
from sentinel.auth import tokens
from sentinel.auth.passwords import verify_password
from sentinel.auth.rate_limit import LoginLimiter
from sentinel.config import Settings
from sentinel.db.models import User, utcnow

log = structlog.get_logger(__name__)
router = APIRouter(prefix="/auth", tags=["auth"])

COOKIE = "sentinel_refresh"
_COOKIE_PATH = "/api/auth"
RefreshCookie = Annotated[str | None, Cookie(alias=COOKIE)]


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(max_length=200)


class SessionOut(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"  # noqa: S105
    expires_in: int
    user: UserOut


def _start_session(user: User, response: Response, settings: Settings) -> SessionOut:
    response.set_cookie(
        COOKIE,
        tokens.issue(user, "refresh", settings),
        max_age=settings.refresh_token_ttl_s,
        path=_COOKIE_PATH,
        httponly=True,
        samesite="strict",
        secure=settings.env == "prod",
    )
    return SessionOut(
        access_token=tokens.issue(user, "access", settings),
        expires_in=settings.access_token_ttl_s,
        user=UserOut.model_validate(user),
    )


@router.post("/login")
async def login(
    body: LoginRequest,
    request: Request,
    response: Response,
    session: SessionDep,
    resources: ResourcesDep,
) -> SessionOut:
    email = body.email.lower()
    client = request.client.host if request.client else "unknown"
    limiter = LoginLimiter(resources.redis)
    if (retry_after := await limiter.retry_after(client, email)) is not None:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "Too many failed attempts, try again later",
            headers={"Retry-After": str(retry_after)},
        )
    user = await session.scalar(select(User).where(User.email == email))
    valid = await verify_password(body.password, user.password_hash if user else None)
    if user is None or not valid or not user.is_active:
        await limiter.failed(client, email)
        log.warning("login failed", client=client)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Wrong e-mail or password")
    await limiter.succeeded(client, email)
    user.last_login_at = utcnow()
    await session.commit()
    return _start_session(user, response, resources.settings)


@router.post("/refresh")
async def refresh(
    response: Response,
    session: SessionDep,
    resources: ResourcesDep,
    cookie: RefreshCookie = None,
) -> SessionOut:
    expired = HTTPException(status.HTTP_401_UNAUTHORIZED, "Session expired, log in again")
    try:
        claims = tokens.decode(cookie or "", "refresh", resources.settings)
    except tokens.InvalidTokenError as error:
        raise expired from error
    user = await session.get(User, claims.user_id)
    if user is None or not user.is_active or user.token_version != claims.token_version:
        raise expired
    if not await tokens.RefreshDenylist(resources.redis).consume(claims):
        log.warning("refresh token used twice", user_id=str(user.id))
        raise expired
    return _start_session(user, response, resources.settings)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(response: Response, resources: ResourcesDep, cookie: RefreshCookie = None) -> None:
    response.delete_cookie(COOKIE, path=_COOKIE_PATH, httponly=True, samesite="strict")
    try:
        claims = tokens.decode(cookie or "", "refresh", resources.settings)
    except tokens.InvalidTokenError:
        return  # nothing left to revoke
    await tokens.RefreshDenylist(resources.redis).revoke(claims)


@router.get("/me")
async def me(user: CurrentUser) -> UserOut:
    return UserOut.model_validate(user)
