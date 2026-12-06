"""Positions: reading, writing and deleting them by record key."""

from sqlalchemy import ColumnElement, delete, func, insert, select, update
from sqlalchemy.ext.asyncio import AsyncConnection

from cadre.exc import InvalidWrite, NotFound
from cadre.logic import coded
from cadre.logic.record import (
    delete_resource,
    find_target,
    get_resource,
    get_resource_by_key,
    page_resources,
    records_for,
    resolve_ref,
    resolve_refs,
    save_resource,
)
from cadre.model import (
    Position,
    PositionSuccessor,
    body_table,
    position_successor_table,
    position_table,
    position_type_table,
    territory_table,
)
from cadre.shapes.position import PositionRead, PositionWrite, SuccessorWrite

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


async def write_successor(
    conn: AsyncConnection, namespace: str, key: str, data: SuccessorWrite
) -> tuple[PositionSuccessor, bool]:
    """Link a position to the one that replaced it; returns the link and if it is new.

    The pair addresses the link, so a repeated write changes only the fields it gives.
    """
    predecessor = await get_position_by_key(conn, namespace, key)
    loc = ("body", "successor")
    successor_id = await resolve_ref(conn, RESOURCE, data.successor, loc)
    if successor_id == predecessor.id:
        raise InvalidWrite("A position cannot be its own successor", loc=loc)
    table = position_successor_table
    pair = {"predecessor_id": predecessor.id, "successor_id": successor_id}
    stmt = select(table).where(
        table.c.predecessor_id == predecessor.id, table.c.successor_id == successor_id
    )
    existing = (await conn.execute(stmt)).one_or_none()
    columns = data.given(creating=existing is None)
    if existing is None:
        insert_stmt = insert(table).values(**pair, **columns).returning(table)
        result = await conn.execute(insert_stmt)
    else:
        update_stmt = (
            update(table)
            .where(
                table.c.predecessor_id == predecessor.id,
                table.c.successor_id == successor_id,
            )
            .values(**columns, updated_at=func.now())
            .returning(table)
        )
        result = await conn.execute(update_stmt)
    return PositionSuccessor(**result.one()._mapping), existing is None


async def list_successors(
    conn: AsyncConnection, position_id: int
) -> list[PositionSuccessor]:
    """List the links to the positions that replaced this one."""
    table = position_successor_table
    await get_position(conn, position_id)
    stmt = (
        select(table)
        .where(table.c.predecessor_id == position_id)
        .order_by(table.c.successor_id)
    )
    return [PositionSuccessor(**row._mapping) for row in await conn.execute(stmt)]


async def list_predecessors(
    conn: AsyncConnection, position_id: int
) -> list[PositionSuccessor]:
    """List the links to the positions this one replaced."""
    table = position_successor_table
    await get_position(conn, position_id)
    stmt = (
        select(table)
        .where(table.c.successor_id == position_id)
        .order_by(table.c.predecessor_id)
    )
    return [PositionSuccessor(**row._mapping) for row in await conn.execute(stmt)]


async def delete_successor(
    conn: AsyncConnection, position_id: int, successor_id: int
) -> None:
    table = position_successor_table
    stmt = (
        delete(table)
        .where(
            table.c.predecessor_id == position_id,
            table.c.successor_id == successor_id,
        )
        .returning(table.c.predecessor_id)
    )
    if (await conn.execute(stmt)).one_or_none() is None:
        msg = f"Position {successor_id} is not a successor of position {position_id}"
        raise NotFound(msg)
