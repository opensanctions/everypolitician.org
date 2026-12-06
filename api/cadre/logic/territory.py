"""Territories: reading them and writing them by record key."""

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncConnection

from cadre.exc import InvalidWrite
from cadre.logic.record import (
    delete_resource,
    find_target,
    get_resource,
    get_resource_by_key,
    page_resources,
    records_for,
    resolve_ref,
    save_resource,
)
from cadre.model import Territory, territory_table
from cadre.shapes.territory import TerritoryRead, TerritoryWrite

RESOURCE = territory_table.name


async def get_territory(conn: AsyncConnection, territory_id: int) -> Territory:
    return Territory(**await get_resource(conn, territory_table, territory_id))


async def get_territory_by_key(
    conn: AsyncConnection, namespace: str, key: str
) -> Territory:
    row = await get_resource_by_key(conn, territory_table, namespace, key)
    return Territory(**row)


async def list_territories(
    conn: AsyncConnection, limit: int, offset: int
) -> tuple[list[Territory], int]:
    rows, total = await page_resources(conn, territory_table, [], limit, offset)
    return [Territory(**row) for row in rows], total


async def write_territory(
    conn: AsyncConnection, namespace: str, key: str, data: TerritoryWrite
) -> tuple[Territory, bool]:
    """Create or update the territory holding a record; returns it and whether created."""
    existing_id = await find_target(conn, territory_table, namespace, key, data.same_as)
    parent_id = None
    if data.parent is not None:
        parent_id = await resolve_ref(conn, RESOURCE, data.parent, ("body", "parent"))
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
    row, created = await save_resource(
        conn, territory_table, existing_id, columns, namespace, key, data.same_as
    )
    return Territory(**row), created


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


async def delete_territory(conn: AsyncConnection, territory_id: int) -> None:
    """Delete a territory and its records, unless something still refers to it."""
    await delete_resource(conn, territory_table, territory_id)
