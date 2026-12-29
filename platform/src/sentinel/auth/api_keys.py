"""API keys of connected applications. Keys are random (256 bit), so a plain SHA-256 is enough."""

import hashlib
import secrets

PREFIX = "snt_"
_SHOWN_CHARS = 12


def generate() -> tuple[str, str, str]:
    """Returns (key shown once to the admin, display prefix, hash to store)."""
    key = PREFIX + secrets.token_urlsafe(32)
    return key, key[:_SHOWN_CHARS], hash_key(key)


def hash_key(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()
