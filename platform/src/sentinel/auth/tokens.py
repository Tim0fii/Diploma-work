"""JWT access and refresh tokens (HS256).

Access tokens are short-lived and stateless. Refresh tokens are rotated on every use: the used id
goes to a Redis denylist until it would have expired anyway. Both carry the user's token_version, so
deactivating a user or resetting a password invalidates everything issued before.
"""

import time
import uuid
from dataclasses import dataclass
from typing import Literal

import jwt
from redis.asyncio import Redis

from sentinel.config import Settings
from sentinel.db.models import User

TokenType = Literal["access", "refresh"]

# Two browser tabs may refresh with the same cookie at the same moment; the second one is still
# accepted for this long after the rotation.
ROTATION_GRACE_S = 10


class InvalidTokenError(Exception):
    pass


@dataclass(frozen=True)
class Claims:
    user_id: uuid.UUID
    token_version: int
    token_id: str
    expires_at: int


def issue(user: User, token_type: TokenType, settings: Settings) -> str:
    now = int(time.time())
    ttl = settings.refresh_token_ttl_s if token_type == "refresh" else settings.access_token_ttl_s  # noqa: S105
    return jwt.encode(
        {
            "sub": str(user.id),
            "typ": token_type,
            "ver": user.token_version,
            "jti": uuid.uuid4().hex,
            "iat": now,
            "exp": now + ttl,
        },
        settings.jwt_secret.get_secret_value(),
        algorithm="HS256",
    )


def decode(token: str, expected_type: TokenType, settings: Settings) -> Claims:
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret.get_secret_value(),
            algorithms=["HS256"],
            options={"require": ["sub", "typ", "ver", "jti", "exp"]},
        )
        if payload["typ"] != expected_type:
            raise InvalidTokenError("wrong token type")
        return Claims(
            user_id=uuid.UUID(payload["sub"]),
            token_version=int(payload["ver"]),
            token_id=str(payload["jti"]),
            expires_at=int(payload["exp"]),
        )
    except (jwt.InvalidTokenError, ValueError) as error:
        raise InvalidTokenError(str(error)) from error


class RefreshDenylist:
    def __init__(self, redis: Redis) -> None:
        self._redis = redis

    async def consume(self, claims: Claims) -> bool:
        """Mark a refresh token as used. False if it was used before (outside the grace period)."""
        now = int(time.time())
        key = self._key(claims)
        ttl = max(1, claims.expires_at - now)
        if await self._redis.set(key, now, nx=True, ex=ttl):
            return True
        used_at = int(await self._redis.get(key) or 0)
        return now - used_at <= ROTATION_GRACE_S

    async def revoke(self, claims: Claims) -> None:
        """Logout: 0 as "used at" means no grace period applies."""
        await self._redis.set(self._key(claims), 0, ex=max(1, claims.expires_at - int(time.time())))

    @staticmethod
    def _key(claims: Claims) -> str:
        return f"auth:refresh:used:{claims.token_id}"
