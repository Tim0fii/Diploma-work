"""Service registry: telemetry discovers services, PostgreSQL remembers them."""

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from sentinel.db.models import Service, ServiceSource
from sentinel.telemetry.red import DiscoveredService


async def known_services(session: AsyncSession) -> list[Service]:
    return list(await session.scalars(select(Service).order_by(Service.name)))


async def register_discovered(
    session: AsyncSession, discovered: list[DiscoveredService]
) -> list[Service]:
    """Add new services, update changed ones, and return all services sorted by name."""
    known = {service.name: service for service in await known_services(session)}
    sources = {source.value for source in ServiceSource}
    changed = {
        found.name: {"name": found.name, "source": found.source, "language": found.language}
        for found in discovered
        if found.source in sources
        and (
            found.name not in known
            or (known[found.name].source, known[found.name].language)
            != (found.source, found.language)
        )
    }
    if not changed:
        return list(known.values())
    # ON CONFLICT: two concurrent requests may discover the same service.
    statement = insert(Service).values(list(changed.values()))
    await session.execute(
        statement.on_conflict_do_update(
            index_elements=[Service.name],
            set_={"source": statement.excluded.source, "language": statement.excluded.language},
        )
    )
    await session.commit()
    session.expire_all()
    return await known_services(session)


async def service_exists(session: AsyncSession, name: str) -> bool:
    count = await session.scalar(
        select(func.count()).select_from(Service).where(Service.name == name)
    )
    return bool(count)
