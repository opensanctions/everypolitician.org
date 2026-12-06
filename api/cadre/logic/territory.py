"""Territories: reading them and writing them by record key."""

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from cadre.exc import InvalidWrite, NotFound
from cadre.keys import NAMESPACE_EP, validate_record_key
from cadre.logic.record import (
    attach_own_record,
    attach_record,
    get_record,
    records_for,
    resolve_ref,
)
from cadre.model import Territory
from cadre.shapes.territory import TerritoryRead, TerritoryWrite

RESOURCE = Territory.__tablename__


async def get_territory(session: AsyncSession, territory_id: int) -> Territory:
    territory = await session.get(Territory, territory_id)
    if territory is None:
        raise NotFound(f"No territory with id {territory_id}")
    return territory


async def get_territory_by_key(
    session: AsyncSession, namespace: str, key: str
) -> Territory:
    record = await get_record(session, RESOURCE, namespace, key)
    if record is None:
        raise NotFound(f"No territory holds the record {namespace}/{key}")
    return await get_territory(session, record.resource_id)


async def list_territories(
    session: AsyncSession, limit: int, offset: int
) -> tuple[list[Territory], int]:
    total = await session.scalar(select(func.count()).select_from(Territory))
    stmt = select(Territory).order_by(Territory.id).limit(limit).offset(offset)
    rows = list(await session.scalars(stmt))
    return rows, total or 0


async def write_territory(
    session: AsyncSession, namespace: str, key: str, data: TerritoryWrite
) -> tuple[Territory, bool]:
    """Create or update the territory holding a record; returns it and whether created.

    A key with no record creates a territory, except in the `ep` namespace, whose keys
    are the application's own IDs and must already exist.
    """
    validate_record_key(namespace, key, loc=("path",))
    for i, ref in enumerate(data.same_as):
        validate_record_key(ref.namespace, ref.key, loc=("body", "same_as", i))
    parent_id = None
    if data.parent is not None:
        parent_id = await resolve_ref(
            session, RESOURCE, data.parent, ("body", "parent")
        )

    record = await get_record(session, RESOURCE, namespace, key)
    if record is None and namespace == NAMESPACE_EP:
        raise NotFound(f"No territory with id {key}", loc=("path",))
    existing_id = None if record is None else record.resource_id
    if data.code is not None:
        await check_code_free(session, data.code, existing_id)

    columns = {
        "code": data.code,
        "label": data.label,
        "level": data.level.value,
        "is_country": data.is_country,
        "is_fixed": data.is_fixed,
        "status": data.status.value,
    }
    created = existing_id is None
    if existing_id is None:
        territory = Territory(**columns)
        session.add(territory)
    else:
        territory = await get_territory(session, existing_id)
        for name, value in columns.items():
            setattr(territory, name, value)
    await session.flush()

    if parent_id == territory.id:
        raise InvalidWrite(
            "A territory cannot be its own parent", loc=("body", "parent")
        )
    territory.parent_id = parent_id

    if created:
        await attach_own_record(session, RESOURCE, territory.id)
    await attach_record(session, RESOURCE, namespace, key, territory.id, loc=("path",))
    for i, ref in enumerate(data.same_as):
        loc = ("body", "same_as", i)
        await attach_record(
            session, RESOURCE, ref.namespace, ref.key, territory.id, loc
        )
    await session.flush()
    return territory, created


async def check_code_free(
    session: AsyncSession, code: str, territory_id: int | None
) -> None:
    stmt = select(Territory.id).where(Territory.code == code)
    holder = await session.scalar(stmt)
    if holder is not None and holder != territory_id:
        msg = f"Code {code!r} belongs to territory {holder}"
        raise InvalidWrite(msg, loc=("body", "code"))


async def read_territories(
    session: AsyncSession, territories: list[Territory]
) -> list[TerritoryRead]:
    """Build read shapes for several territories with one query for their records."""
    records = await records_for(session, RESOURCE, [t.id for t in territories])
    return [TerritoryRead.of(t, records[t.id]) for t in territories]


async def read_territory(session: AsyncSession, territory: Territory) -> TerritoryRead:
    return (await read_territories(session, [territory]))[0]
