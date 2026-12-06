"""Records, and the resources addressed through them.

A record is unique per (resource, namespace, key), so one external ID sits on at most
one live resource. Every resource also carries an `ep` record with its own serial ID,
written on creation, so the application's IDs are addressed like any other key.

The resource functions take the resource's table, whose name is the record's
`resource`, and hold the steps every record-addressed resource shares.
"""

from collections import defaultdict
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

from cadre.exc import Conflict, Loc, NotFound
from cadre.keys import NAMESPACE_EP, validate_record_key
from cadre.logic.coded import check_unreferenced, differs, noun
from cadre.model import Record, record_table
from cadre.shapes.common import RecordRef


async def get_record(
    conn: AsyncConnection, resource: str, namespace: str, key: str
) -> Record | None:
    stmt = select(record_table).where(
        record_table.c.resource == resource,
        record_table.c.namespace == namespace,
        record_table.c.key == key,
    )
    row = (await conn.execute(stmt)).one_or_none()
    return None if row is None else Record(**row._mapping)


async def attach_record(
    conn: AsyncConnection,
    resource: str,
    namespace: str,
    key: str,
    resource_id: int,
    loc: Loc | None = None,
) -> tuple[Record, bool]:
    """Attach a record to a resource, or bump `updated_at` if it is attached already.

    Returns the record and whether it was newly attached.

    A record attached to another resource of the same type is a conflict: whether the
    write should merge the two instead is open, so it is rejected.
    """
    record = await get_record(conn, resource, namespace, key)
    if record is None:
        insert_stmt = (
            insert(record_table)
            .values(
                resource=resource, namespace=namespace, key=key, resource_id=resource_id
            )
            .returning(record_table)
        )
        result = await conn.execute(insert_stmt)
    elif record.resource_id != resource_id:
        msg = f"Record {namespace}/{key} is attached to {resource} {record.resource_id}"
        raise Conflict(msg, loc=loc)
    else:
        update_stmt = (
            update(record_table)
            .where(
                record_table.c.resource == resource,
                record_table.c.namespace == namespace,
                record_table.c.key == key,
            )
            .values(updated_at=func.now())
            .returning(record_table)
        )
        result = await conn.execute(update_stmt)
    return Record(**result.one()._mapping), record is None


async def attach_own_record(
    conn: AsyncConnection, resource: str, resource_id: int
) -> None:
    """Give a newly created resource its `ep` record."""
    await attach_record(conn, resource, NAMESPACE_EP, str(resource_id), resource_id)


async def resolve_ref(
    conn: AsyncConnection, resource: str, ref: RecordRef, loc: Loc | None = None
) -> int:
    """Return the ID of the resource holding a record, or raise `NotFound`."""
    record = await get_record(conn, resource, ref.namespace, ref.key)
    if record is None:
        msg = f"No {resource} holds the record {ref.namespace}/{ref.key}"
        raise NotFound(msg, loc=loc)
    return record.resource_id


async def resolve_refs(
    conn: AsyncConnection,
    values: dict[str, Any],
    refs: dict[str, tuple[str, str]],
) -> None:
    """Replace each given reference field by the ID column it resolves to, in place.

    `refs` maps a field to the resource it refers to and the column it fills.
    """
    for field, (resource, column) in refs.items():
        if field in values:
            ref = values.pop(field)
            loc = ("body", field)
            values[column] = (
                None if ref is None else await resolve_ref(conn, resource, ref, loc)
            )


async def records_for(
    conn: AsyncConnection, resource: str, resource_ids: Sequence[int]
) -> dict[int, list[Record]]:
    """Return the records of several resources, keyed by resource ID."""
    records: dict[int, list[Record]] = defaultdict(list)
    if not resource_ids:
        return records
    stmt = (
        select(record_table)
        .where(
            record_table.c.resource == resource,
            record_table.c.resource_id.in_(resource_ids),
        )
        .order_by(record_table.c.namespace, record_table.c.key)
    )
    for row in await conn.execute(stmt):
        record = Record(**row._mapping)
        records[record.resource_id].append(record)
    return records


async def get_resource(
    conn: AsyncConnection, table: Table, resource_id: int
) -> RowMapping:
    stmt = select(table).where(table.c.id == resource_id)
    row = (await conn.execute(stmt)).one_or_none()
    if row is None:
        raise NotFound(f"No {noun(table)} with id {resource_id}")
    return row._mapping


async def get_resource_by_key(
    conn: AsyncConnection, table: Table, namespace: str, key: str
) -> RowMapping:
    record = await get_record(conn, table.name, namespace, key)
    if record is None:
        raise NotFound(f"No {noun(table)} holds the record {namespace}/{key}")
    return await get_resource(conn, table, record.resource_id)


async def page_resources(
    conn: AsyncConnection,
    table: Table,
    conditions: Sequence[ColumnElement[bool]],
    limit: int,
    offset: int,
) -> tuple[list[RowMapping], int]:
    """Return one page of rows matching all conditions, in id order, and the total."""
    count = select(func.count()).select_from(table).where(*conditions)
    total = await conn.scalar(count)
    stmt = (
        select(table)
        .where(*conditions)
        .order_by(table.c.id)
        .limit(limit)
        .offset(offset)
    )
    rows = [row._mapping for row in await conn.execute(stmt)]
    return rows, total or 0


async def find_target(
    conn: AsyncConnection,
    table: Table,
    namespace: str,
    key: str,
    same_as: Sequence[RecordRef],
) -> int | None:
    """Return the ID of the resource a write by key addresses, or None to create one.

    A key with no record creates, except in the `ep` namespace, whose keys are the
    application's own IDs and must already exist.
    """
    validate_record_key(namespace, key, loc=("path",))
    for i, ref in enumerate(same_as):
        validate_record_key(ref.namespace, ref.key, loc=("body", "same_as", i))
    record = await get_record(conn, table.name, namespace, key)
    if record is None and namespace == NAMESPACE_EP:
        raise NotFound(f"No {noun(table)} with id {key}", loc=("path",))
    return None if record is None else record.resource_id


async def save_resource(
    conn: AsyncConnection,
    table: Table,
    existing_id: int | None,
    columns: dict[str, Any],
    namespace: str,
    key: str,
    same_as: Sequence[RecordRef],
) -> tuple[RowMapping, bool]:
    """Insert or update a resource and attach the records of the write.

    Returns the row and whether it was created. `changed_at` moves when a column
    differs from what is stored or a record is newly attached; a repeated record is
    not a change.
    """
    resource = table.name
    if existing_id is None:
        stmt = insert(table).values(**columns).returning(table)
        row = (await conn.execute(stmt)).one()._mapping
        await attach_own_record(conn, resource, row["id"])
    else:
        existing = await get_resource(conn, table, existing_id)
        if differs(existing, columns):
            columns = {**columns, "changed_at": func.now()}
        row = await update_resource(conn, table, existing_id, columns)

    resource_id = row["id"]
    _, added = await attach_record(
        conn, resource, namespace, key, resource_id, loc=("path",)
    )
    for i, ref in enumerate(same_as):
        loc = ("body", "same_as", i)
        _, ref_added = await attach_record(
            conn, resource, ref.namespace, ref.key, resource_id, loc
        )
        added = added or ref_added
    if added and existing_id is not None and "changed_at" not in columns:
        changed_at = {"changed_at": func.now()}
        row = await update_resource(conn, table, existing_id, changed_at)
    return row, existing_id is None


async def update_resource(
    conn: AsyncConnection, table: Table, resource_id: int, columns: dict[str, Any]
) -> RowMapping:
    stmt = (
        update(table)
        .where(table.c.id == resource_id)
        .values(**columns)
        .returning(table)
    )
    row: RowMapping = (await conn.execute(stmt)).one()._mapping
    return row


async def delete_resource(
    conn: AsyncConnection, table: Table, resource_id: int
) -> None:
    """Delete a resource and its records, unless a row anywhere still refers to it.

    The records go with the resource, so their keys are free to create a new one.
    """
    await get_resource(conn, table, resource_id)
    await check_unreferenced(conn, table, resource_id)
    await conn.execute(
        delete(record_table).where(
            record_table.c.resource == table.name,
            record_table.c.resource_id == resource_id,
        )
    )
    await conn.execute(delete(table).where(table.c.id == resource_id))
