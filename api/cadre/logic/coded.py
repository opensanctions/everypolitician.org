"""Reads and writes shared by the reference resources, which are addressed by code.

Body types, position types, regimes and rules carry no records: their code is the
primary key and the only address.
"""

from collections.abc import Mapping, Sequence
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
    conn: AsyncConnection,
    table: Table,
    code: str,
    columns: dict[str, Any],
    changed: bool = False,
) -> tuple[RowMapping, bool]:
    """Create or replace the row with a code; returns it and whether it was created.

    `changed_at` moves when a column differs from what is stored, or when the caller
    says that something beyond the columns changed.
    """
    stmt = select(table).where(table.c.code == code)
    existing = (await conn.execute(stmt)).one_or_none()
    if existing is None:
        insert_stmt = insert(table).values(code=code, **columns).returning(table)
        return (await conn.execute(insert_stmt)).one()._mapping, True
    if changed or differs(existing._mapping, columns):
        columns = {**columns, "changed_at": func.now()}
    update_stmt = (
        update(table).where(table.c.code == code).values(**columns).returning(table)
    )
    return (await conn.execute(update_stmt)).one()._mapping, False


def differs(row: Mapping[Any, Any], columns: dict[str, Any]) -> bool:
    """Tell whether any of the columns holds a value other than the stored row's."""
    return any(row[name] != value for name, value in columns.items())


async def remove(conn: AsyncConnection, table: Table, code: str) -> None:
    result = await conn.execute(delete(table).where(table.c.code == code))
    if result.rowcount == 0:
        raise NotFound(f"No {noun(table)} with code {code!r}")
