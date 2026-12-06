"""Records: the external identifiers a resource carries, and lookup through them.

A record is unique per (resource, namespace, key), so one external ID sits on at most
one live resource. Every resource also carries an `ep` record with its own serial ID,
written on creation, so the application's IDs are addressed like any other key.
"""

from collections import defaultdict
from collections.abc import Sequence

from sqlalchemy import func, insert, select, update
from sqlalchemy.ext.asyncio import AsyncConnection

from cadre.exc import Conflict, Loc, NotFound
from cadre.keys import NAMESPACE_EP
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
