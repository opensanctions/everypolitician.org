"""Reads and writes shared by the reference resources, which are addressed by code.

Body types, position types, regimes and rules carry no records: their code is the
primary key and the only address.
"""

from collections.abc import Sequence
from typing import Any

from sqlalchemy import (
    ColumnElement,
    RowMapping,
    Table,
    delete,
    func,
    insert,
    select,
    update,
)
from sqlalchemy.ext.asyncio import AsyncConnection

from cadre.exc import NotFound


def noun(table: Table) -> str:
    return table.name.replace("_", " ")


async def exists(conn: AsyncConnection, table: Table, code: str) -> bool:
    stmt = select(table.c.code).where(table.c.code == code)
    return await conn.scalar(stmt) is not None


async def fetch(conn: AsyncConnection, table: Table, code: str) -> RowMapping:
    stmt = select(table).where(table.c.code == code)
    row = (await conn.execute(stmt)).one_or_none()
    if row is None:
        raise NotFound(f"No {noun(table)} with code {code!r}")
    return row._mapping


async def fetch_page(
    conn: AsyncConnection,
    table: Table,
    conditions: Sequence[ColumnElement[bool]],
    limit: int,
    offset: int,
) -> tuple[list[RowMapping], int]:
    """Return one page of rows matching all conditions, in code order, and the total."""
    count = select(func.count()).select_from(table).where(*conditions)
    total = await conn.scalar(count)
    stmt = (
        select(table)
        .where(*conditions)
        .order_by(table.c.code)
        .limit(limit)
        .offset(offset)
    )
    rows = [row._mapping for row in await conn.execute(stmt)]
    return rows, total or 0


async def upsert(
    conn: AsyncConnection, table: Table, code: str, columns: dict[str, Any]
) -> tuple[RowMapping, bool]:
    """Create or replace the row with a code; returns it and whether it was created."""
    created = not await exists(conn, table, code)
    if created:
        stmt = insert(table).values(code=code, **columns).returning(table)
        result = await conn.execute(stmt)
    else:
        update_stmt = (
            update(table).where(table.c.code == code).values(**columns).returning(table)
        )
        result = await conn.execute(update_stmt)
    return result.one()._mapping, created


async def remove(conn: AsyncConnection, table: Table, code: str) -> None:
    result = await conn.execute(delete(table).where(table.c.code == code))
    if result.rowcount == 0:
        raise NotFound(f"No {noun(table)} with code {code!r}")
