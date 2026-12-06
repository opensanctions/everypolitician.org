"""Territories: reading them and writing them by record key."""

from typing import Any

from sqlalchemy import func, insert, select, update
from sqlalchemy.ext.asyncio import AsyncConnection

from cadre.exc import InvalidWrite, NotFound
from cadre.keys import NAMESPACE_EP, validate_record_key
from cadre.logic.coded import differs
from cadre.logic.record import (
    attach_own_record,
    attach_record,
    get_record,
    records_for,
    resolve_ref,
)
from cadre.model import Territory, territory_table
from cadre.shapes.territory import TerritoryRead, TerritoryWrite

RESOURCE = territory_table.name


async def get_territory(conn: AsyncConnection, territory_id: int) -> Territory:
    stmt = select(territory_table).where(territory_table.c.id == territory_id)
    row = (await conn.execute(stmt)).one_or_none()
    if row is None:
        raise NotFound(f"No territory with id {territory_id}")
    return Territory(**row._mapping)


async def get_territory_by_key(
    conn: AsyncConnection, namespace: str, key: str
) -> Territory:
    record = await get_record(conn, RESOURCE, namespace, key)
    if record is None:
        raise NotFound(f"No territory holds the record {namespace}/{key}")
    return await get_territory(conn, record.resource_id)


async def list_territories(
    conn: AsyncConnection, limit: int, offset: int
) -> tuple[list[Territory], int]:
    total = await conn.scalar(select(func.count()).select_from(territory_table))
    stmt = (
        select(territory_table)
        .order_by(territory_table.c.id)
        .limit(limit)
        .offset(offset)
    )
    rows = [Territory(**row._mapping) for row in await conn.execute(stmt)]
    return rows, total or 0


async def write_territory(
    conn: AsyncConnection, namespace: str, key: str, data: TerritoryWrite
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
        parent_id = await resolve_ref(conn, RESOURCE, data.parent, ("body", "parent"))

    record = await get_record(conn, RESOURCE, namespace, key)
    if record is None and namespace == NAMESPACE_EP:
        raise NotFound(f"No territory with id {key}", loc=("path",))
    existing_id = None if record is None else record.resource_id
    if data.code is not None:
        await check_code_free(conn, data.code, existing_id)
    if existing_id is not None and parent_id == existing_id:
        raise InvalidWrite(
            "A territory cannot be its own parent", loc=("body", "parent")
        )

    columns: dict[str, Any] = {
        "code": data.code,
        "label": data.label,
        "level": data.level.value,
        "is_country": data.is_country,
        "status": data.status.value,
        "population": data.population,
        "parent_id": parent_id,
    }
    if existing_id is None:
        stmt = insert(territory_table).values(**columns).returning(territory_table)
        territory = Territory(**(await conn.execute(stmt)).one()._mapping)
        await attach_own_record(conn, RESOURCE, territory.id)
    else:
        existing = await get_territory(conn, existing_id)
        if differs(existing.model_dump(mode="json"), columns):
            columns["changed_at"] = func.now()
        territory = await update_territory(conn, existing_id, columns)

    # A newly attached record is a change to the territory, a repeated one is not.
    _, added = await attach_record(
        conn, RESOURCE, namespace, key, territory.id, loc=("path",)
    )
    for i, ref in enumerate(data.same_as):
        loc = ("body", "same_as", i)
        _, ref_added = await attach_record(
            conn, RESOURCE, ref.namespace, ref.key, territory.id, loc
        )
        added = added or ref_added
    if added and existing_id is not None and "changed_at" not in columns:
        changed_at = {"changed_at": func.now()}
        territory = await update_territory(conn, existing_id, changed_at)
    return territory, existing_id is None


async def update_territory(
    conn: AsyncConnection, territory_id: int, columns: dict[str, Any]
) -> Territory:
    stmt = (
        update(territory_table)
        .where(territory_table.c.id == territory_id)
        .values(**columns)
        .returning(territory_table)
    )
    return Territory(**(await conn.execute(stmt)).one()._mapping)


async def check_code_free(
    conn: AsyncConnection, code: str, territory_id: int | None
) -> None:
    stmt = select(territory_table.c.id).where(territory_table.c.code == code)
    holder = await conn.scalar(stmt)
    if holder is not None and holder != territory_id:
        msg = f"Code {code!r} belongs to territory {holder}"
        raise InvalidWrite(msg, loc=("body", "code"))


async def read_territories(
    conn: AsyncConnection, territories: list[Territory]
) -> list[TerritoryRead]:
    """Build read shapes for several territories with one query for their records."""
    records = await records_for(conn, RESOURCE, [t.id for t in territories])
    return [TerritoryRead.of(t, records[t.id]) for t in territories]


async def read_territory(conn: AsyncConnection, territory: Territory) -> TerritoryRead:
    return (await read_territories(conn, [territory]))[0]
