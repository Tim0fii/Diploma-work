"""Operational commands: ``python -m sentinel.cli migrate | bootstrap-admin``."""

import argparse
import asyncio
import os
import sys

from alembic import command
from alembic.config import Config
from pydantic import EmailStr, TypeAdapter
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from sentinel.auth.passwords import hash_password
from sentinel.db.models import Role, User


def alembic_config(database_url: str) -> Config:
    config = Config()
    config.set_main_option("script_location", "sentinel.db:migrations")
    config.set_main_option("sqlalchemy.url", database_url.replace("%", "%%"))
    return config


async def bootstrap_admin(database_url: str, email: str, password: str) -> bool:
    """Create the first admin. Does nothing (returns False) when any user exists already."""
    email = TypeAdapter(EmailStr).validate_python(email).lower()
    engine = create_async_engine(database_url)
    try:
        async with AsyncSession(engine) as session:
            if await session.scalar(select(User.id).limit(1)):
                return False
            password_hash = await hash_password(password)
            session.add(User(email=email, password_hash=password_hash, role=Role.ADMIN))
            await session.commit()
            return True
    finally:
        await engine.dispose()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="sentinel", description=__doc__)
    parser.add_argument("command", choices=["migrate", "bootstrap-admin"])
    args = parser.parse_args(argv)
    database_url = os.environ["SENTINEL_DATABASE_URL"]

    if args.command == "migrate":
        command.upgrade(alembic_config(database_url), "head")
        print("database schema is up to date")
        return 0

    email = os.environ.get("SENTINEL_ADMIN_EMAIL")
    password = os.environ.get("SENTINEL_ADMIN_PASSWORD")
    if not email or not password:
        print("SENTINEL_ADMIN_EMAIL / SENTINEL_ADMIN_PASSWORD not set", file=sys.stderr)
        return 1
    created = asyncio.run(bootstrap_admin(database_url, email, password))
    print(f"admin {email} created" if created else "users exist already, nothing to do")
    return 0


if __name__ == "__main__":
    sys.exit(main())
