"""Positions: reading, writing and deleting them by record key."""

from sqlalchemy import ColumnElement
from sqlalchemy.ext.asyncio import AsyncConnection

from cadre.logic import coded
from cadre.logic.record import (
    delete_resource,
    find_target,
    get_resource,
    get_resource_by_key,
    page_resources,
    records_for,
    resolve_refs,
    save_resource,
)
from cadre.model import (
    Position,
    body_table,
    position_table,
    position_type_table,
    territory_table,
)
from cadre.shapes.position import PositionRead, PositionWrite

RESOURCE = position_table.name


async def get_position(conn: AsyncConnection, position_id: int) -> Position:
    return Position(**await get_resource(conn, position_table, position_id))


async def get_position_by_key(
    conn: AsyncConnection, namespace: str, key: str
) -> Position:
    return Position(**await get_resource_by_key(conn, position_table, namespace, key))


async def list_positions(
    conn: AsyncConnection,
    limit: int,
    offset: int,
    territories: list[int] | None = None,
    bodies: list[int] | None = None,
    position_types: list[str] | None = None,
    aligned: bool | None = None,
) -> tuple[list[Position], int]:
    """List positions, optionally filtered by territory, body, type and alignment.

    Several values of one filter widen the match; different filters narrow it.
    `aligned` keeps the positions that have a type, or with false those that do not.
    """
    table = position_table
    conditions: list[ColumnElement[bool]] = []
    if territories:
        conditions.append(table.c.territory_id.in_(territories))
    if bodies:
        conditions.append(table.c.body_id.in_(bodies))
    if position_types:
        conditions.append(table.c.position_type_code.in_(position_types))
    if aligned is not None:
        type_code = table.c.position_type_code
        conditions.append(type_code.is_not(None) if aligned else type_code.is_(None))
    rows, total = await page_resources(conn, table, conditions, limit, offset)
    return [Position(**row) for row in rows], total


async def write_position(
    conn: AsyncConnection, namespace: str, key: str, data: PositionWrite
) -> tuple[Position, bool]:
    """Create or update the position holding a record; returns it and whether created.

    Only the fields the write gives are changed, so a crawler re-sending a position
    leaves the type an alignment set alone.
    """
    existing_id = await find_target(conn, position_table, namespace, key, data.same_as)
    columns = data.given(creating=existing_id is None)
    refs = {
        "territory": (territory_table.name, "territory_id"),
        "body": (body_table.name, "body_id"),
    }
    await resolve_refs(conn, columns, refs)
    await coded.check_codes(conn, columns, {"position_type_code": position_type_table})
    row, created = await save_resource(
        conn, position_table, existing_id, columns, namespace, key, data.same_as
    )
    return Position(**row), created


async def delete_position(conn: AsyncConnection, position_id: int) -> None:
    """Delete a position and its records, unless something still refers to it."""
    await delete_resource(conn, position_table, position_id)


async def read_positions(
    conn: AsyncConnection, positions: list[Position]
) -> list[PositionRead]:
    """Build read shapes for several positions with one query for their records."""
    records = await records_for(conn, RESOURCE, [p.id for p in positions])
    return [PositionRead.of(p, records[p.id]) for p in positions]


async def read_position(conn: AsyncConnection, position: Position) -> PositionRead:
    return (await read_positions(conn, [position]))[0]
