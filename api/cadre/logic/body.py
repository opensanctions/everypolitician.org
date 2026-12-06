"""Bodies: reading them and writing them by record key."""

from sqlalchemy import ColumnElement
from sqlalchemy.ext.asyncio import AsyncConnection

from cadre.exc import InvalidWrite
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
from cadre.model import Body, body_table, body_type_table, territory_table
from cadre.shapes.body import BodyRead, BodyWrite

RESOURCE = body_table.name


async def get_body(conn: AsyncConnection, body_id: int) -> Body:
    return Body(**await get_resource(conn, body_table, body_id))


async def get_body_by_key(conn: AsyncConnection, namespace: str, key: str) -> Body:
    return Body(**await get_resource_by_key(conn, body_table, namespace, key))


async def list_bodies(
    conn: AsyncConnection,
    limit: int,
    offset: int,
    territories: list[int] | None = None,
    body_types: list[str] | None = None,
    parents: list[int] | None = None,
) -> tuple[list[Body], int]:
    """List bodies, optionally filtered by territory, body type and parent.

    Several values of one filter widen the match; different filters narrow it.
    """
    conditions: list[ColumnElement[bool]] = []
    if territories:
        conditions.append(body_table.c.territory_id.in_(territories))
    if body_types:
        conditions.append(body_table.c.body_type_code.in_(body_types))
    if parents:
        conditions.append(body_table.c.parent_id.in_(parents))
    rows, total = await page_resources(conn, body_table, conditions, limit, offset)
    return [Body(**row) for row in rows], total


async def write_body(
    conn: AsyncConnection, namespace: str, key: str, data: BodyWrite
) -> tuple[Body, bool]:
    """Create or update the body holding a record; returns it and whether created.

    Only the fields the write gives are changed.
    """
    existing_id = await find_target(conn, body_table, namespace, key, data.same_as)
    columns = data.given(creating=existing_id is None)
    territories = territory_table.name
    refs = {
        "territory": (territories, "territory_id"),
        "seat": (territories, "seat_id"),
        "parent": (RESOURCE, "parent_id"),
    }
    await resolve_refs(conn, columns, refs)
    if existing_id is not None and columns.get("parent_id") == existing_id:
        raise InvalidWrite("A body cannot be its own parent", loc=("body", "parent"))
    await coded.check_codes(conn, columns, {"body_type_code": body_type_table})
    row, created = await save_resource(
        conn, body_table, existing_id, columns, namespace, key, data.same_as
    )
    return Body(**row), created


async def read_bodies(conn: AsyncConnection, bodies: list[Body]) -> list[BodyRead]:
    """Build read shapes for several bodies with one query for their records."""
    records = await records_for(conn, RESOURCE, [b.id for b in bodies])
    return [BodyRead.of(b, records[b.id]) for b in bodies]


async def read_body(conn: AsyncConnection, body: Body) -> BodyRead:
    return (await read_bodies(conn, [body]))[0]


async def delete_body(conn: AsyncConnection, body_id: int) -> None:
    """Delete a body and its records, unless something still refers to it."""
    await delete_resource(conn, body_table, body_id)
