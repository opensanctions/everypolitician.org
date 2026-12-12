"""Position pages: URLs that may describe a position, queued for reading."""

from sqlalchemy import ColumnElement, select
from sqlalchemy.ext.asyncio import AsyncConnection

from cadre.logic import coded
from cadre.logic.operation import Operation
from cadre.logic.position import get_position, get_position_by_key
from cadre.logic.record import mark_changed, page_resources
from cadre.model import (
    PageStatus,
    PositionPage,
    position_page_table,
    position_table,
)
from cadre.shapes.position_page import PositionPageWrite


async def write_page(
    conn: AsyncConnection,
    namespace: str,
    key: str,
    data: PositionPageWrite,
    op: Operation,
) -> tuple[PositionPage, bool]:
    """Create or change the page of a position at a URL; returns it and if created.

    The operation's account, when it creates a page, is its author; later writes
    keep it.
    """
    position = await get_position_by_key(conn, namespace, key)
    address = {"position_id": position.id, "url": data.url}
    table = position_page_table
    author = {"author": op.account.id}
    row, created, changed = await coded.upsert_by(conn, table, address, data, author)
    if changed:
        await mark_changed(conn, position_table, [position.id])
        op.touch(position_table.name, position.id)
    return PositionPage(**row), created


async def list_position_pages(
    conn: AsyncConnection, position_id: int
) -> list[PositionPage]:
    await get_position(conn, position_id)
    table = position_page_table
    stmt = select(table).where(table.c.position_id == position_id).order_by(table.c.id)
    return [PositionPage(**row._mapping) for row in await conn.execute(stmt)]


async def list_pages(
    conn: AsyncConnection,
    limit: int,
    offset: int,
    statuses: list[PageStatus] | None = None,
) -> tuple[list[PositionPage], int]:
    """List the pages of all positions, optionally only those in the given statuses.

    The agentic workflow reads candidates from here.
    """
    table = position_page_table
    conditions: list[ColumnElement[bool]] = []
    if statuses:
        conditions.append(table.c.status.in_([s.value for s in statuses]))
    rows, total = await page_resources(conn, table, conditions, limit, offset)
    return [PositionPage(**row) for row in rows], total
