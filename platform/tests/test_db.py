from alembic import command

from sentinel.cli import alembic_config, bootstrap_admin


def test_migrations_match_models(database: str) -> None:
    command.check(alembic_config(database))  # raises when a migration is missing


async def test_bootstrap_admin_only_when_there_are_no_users(client, settings) -> None:  # type: ignore[no-untyped-def]
    url = settings.database_url
    assert await bootstrap_admin(url, "Root@Example.com", "correct horse battery")
    assert not await bootstrap_admin(url, "second@example.com", "correct horse battery")

    response = await client.post(
        "/api/auth/login",
        json={"email": "root@example.com", "password": "correct horse battery"},
    )
    assert response.json()["user"]["role"] == "admin"
