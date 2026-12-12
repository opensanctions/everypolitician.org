"""Reads and writes shared by the reference resources, which are addressed by code.

Body types, position types, regimes and rules carry no records: their code is the
primary key and the only address. The comparison and reference checks here serve the
record-addressed resources as well.
"""

from collections.abc import Mapping, Sequence
from typing import Any

from sqlalchemy import (
    Column,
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

from cadre.exc import InvalidWrite, NotFound
from cadre.logic.operation import Operation
from cadre.model import reconcile_table
from cadre.shapes.common import WriteModel


def noun(table: Table) -> str:
    return table.name.replace("_", " ")


async def exists(conn: AsyncConnection, table: Table, code: str) -> bool:
    stmt = select(table.c.code).where(table.c.code == code)
    return await conn.scalar(stmt) is not None


async def check_codes(
    conn: AsyncConnection, values: Mapping[str, Any], fields: Mapping[str, Table]
) -> None:
    """Raise `NotFound` for a given, non-null code field that names no row."""
    for field, table in fields.items():
        code = values.get(field)
        if code is not None and not await exists(conn, table, code):
            msg = f"No {noun(table)} with code {code!r}"
            raise NotFound(msg, loc=("body", field))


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
    op: Operation,
    changed: bool = False,
) -> tuple[RowMapping, bool]:
    """Create or replace the row with a code; returns it and whether it was created.

    `changed_at` moves when a column differs from what is stored, or when the caller
    says that something beyond the columns changed.
    """
    stmt = select(table).where(table.c.code == code)
    existing = (await conn.execute(stmt)).one_or_none()
    if existing is None:
        op.touch(table.name, code)
        insert_stmt = insert(table).values(code=code, **columns).returning(table)
        return (await conn.execute(insert_stmt)).one()._mapping, True
    if changed or differs(existing._mapping, columns):
        op.touch(table.name, code)
        columns = {**columns, "changed_at": func.now()}
    update_stmt = (
        update(table).where(table.c.code == code).values(**columns).returning(table)
    )
    return (await conn.execute(update_stmt)).one()._mapping, False


async def upsert_by(
    conn: AsyncConnection,
    table: Table,
    address: dict[str, Any],
    data: WriteModel,
    on_create: dict[str, Any] | None = None,
) -> tuple[RowMapping, bool, bool]:
    """Create or change the row a set of columns addresses.

    For rows without an id of their own, a link or a page, whose natural key is the
    address. The write changes only the fields it gives, and `updated_at` moves on
    every write. Returns the row, whether it was created, and whether it was created
    or a value differs from what was stored, for the caller to mark its owner changed.
    `on_create` holds columns set only when the row is new, such as its author.
    """
    match = [table.c[name] == value for name, value in address.items()]
    existing = (await conn.execute(select(table).where(*match))).one_or_none()
    columns = data.given(creating=existing is None)
    if existing is None:
        values = {**address, **columns, **(on_create or {})}
        insert_stmt = insert(table).values(**values).returning(table)
        return (await conn.execute(insert_stmt)).one()._mapping, True, True
    changed = differs(existing._mapping, columns)
    update_stmt = (
        update(table)
        .where(*match)
        .values(**columns, updated_at=func.now())
        .returning(table)
    )
    return (await conn.execute(update_stmt)).one()._mapping, False, changed


def differs(row: Mapping[Any, Any], columns: dict[str, Any]) -> bool:
    """Tell whether any of the columns holds a value other than the stored row's."""
    return any(row[name] != value for name, value in columns.items())


async def remove(conn: AsyncConnection, table: Table, code: str, op: Operation) -> None:
    """Delete the row with a code, unless a row anywhere still refers to it."""
    await fetch(conn, table, code)
    op.touch(table.name, code)
    await check_unreferenced(conn, table, code)
    await conn.execute(delete(table).where(table.c.code == code))
    await drop_index_row(conn, table.name, code)


async def drop_index_row(conn: AsyncConnection, resource: str, key: str) -> None:
    """Delete a resource's reconcile row, a derived row that goes with the resource."""
    stmt = delete(reconcile_table).where(
        reconcile_table.c.resource == resource, reconcile_table.c.key == key
    )
    await conn.execute(stmt)


async def check_unreferenced(conn: AsyncConnection, table: Table, key: Any) -> None:
    """Raise `InvalidWrite` while any row still refers to the row with this key.

    The referring columns come from the foreign keys on the metadata, so a new table
    pointing at this one is covered without a change here. A foreign key that cascades
    on delete does not hold the row back.
    """
    for column in referring_columns(table):
        stmt = select(column).where(column == key).limit(1)
        if await conn.scalar(stmt) is not None:
            name = f"{column.table.name}.{column.name}"
            msg = f"{noun(table).capitalize()} {key!r} is referred to by {name}"
            raise InvalidWrite(msg)


def referring_columns(table: Table, cascading: bool = False) -> list[Column[Any]]:
    """Return the foreign-key columns naming the table's primary key.

    Columns that cascade on delete are left out, since they never hold a delete
    back, unless `cascading` asks for every referrer.
    """
    columns: list[Column[Any]] = []
    for other in table.metadata.sorted_tables:
        for fk in other.foreign_keys:
            target = fk.column
            if (
                target.table is table
                and target.primary_key
                and (cascading or fk.ondelete != "CASCADE")
            ):
                columns.append(fk.parent)
    return columns
