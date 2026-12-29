"""Argon2id password hashing. Hashing is CPU-bound, so it runs in a worker thread."""

import asyncio

from pwdlib import PasswordHash

_hasher = PasswordHash.recommended()
# Verified when the e-mail is unknown, so response time does not reveal which accounts exist.
_DUMMY_HASH = _hasher.hash("not-a-real-password")


async def hash_password(password: str) -> str:
    return await asyncio.to_thread(_hasher.hash, password)


async def verify_password(password: str, password_hash: str | None) -> bool:
    valid = await asyncio.to_thread(_hasher.verify, password, password_hash or _DUMMY_HASH)
    return valid and password_hash is not None
