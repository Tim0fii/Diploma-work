"""Login throttling: counts failed attempts per client address and e-mail in Redis."""

from redis.asyncio import Redis

MAX_FAILURES = 10
WINDOW_S = 15 * 60


class LoginLimiter:
    def __init__(self, redis: Redis) -> None:
        self._redis = redis

    async def retry_after(self, client: str, email: str) -> int | None:
        """Seconds to wait when the limit is reached, otherwise None."""
        key = self._key(client, email)
        if int(await self._redis.get(key) or 0) < MAX_FAILURES:
            return None
        return max(1, int(await self._redis.ttl(key)))

    async def failed(self, client: str, email: str) -> None:
        key = self._key(client, email)
        async with self._redis.pipeline(transaction=True) as pipe:
            pipe.incr(key)
            pipe.expire(key, WINDOW_S, nx=True)
            await pipe.execute()

    async def succeeded(self, client: str, email: str) -> None:
        await self._redis.delete(self._key(client, email))

    @staticmethod
    def _key(client: str, email: str) -> str:
        return f"auth:login:failed:{client}:{email}"
