"""Records: the external identifiers a resource carries, and lookup through them.

A record is unique per (resource, namespace, key), so one external ID sits on at most
one live resource. Every resource also carries an `ep` record with its own serial ID,
written on creation, so the application's IDs are addressed like any other key.
"""

from collections import defaultdict
from collections.abc import Sequence
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from cadre.exc import Conflict, Loc, NotFound
from cadre.keys import NAMESPACE_EP
from cadre.model import Record
from cadre.shapes.common import RecordRef


async def get_record(
    session: AsyncSession, resource: str, namespace: str, key: str
) -> Record | None:
    return await session.get(Record, (resource, namespace, key))


async def attach_record(
    session: AsyncSession,
    resource: str,
    namespace: str,
    key: str,
    resource_id: int,
    loc: Loc | None = None,
) -> Record:
    """Attach a record to a resource, or bump `last_seen` if it is attached already.

    A record attached to another resource of the same type is a conflict: whether the
    write should merge the two instead is open, so it is rejected.
    """
    record = await get_record(session, resource, namespace, key)
    if record is None:
        record = Record(
            resource=resource, namespace=namespace, key=key, resource_id=resource_id
        )
        session.add(record)
        await session.flush()
        return record
    if record.resource_id != resource_id:
        msg = f"Record {namespace}/{key} is attached to {resource} {record.resource_id}"
        raise Conflict(msg, loc=loc)
    record.last_seen = datetime.now(UTC)
    return record


async def attach_own_record(
    session: AsyncSession, resource: str, resource_id: int
) -> None:
    """Give a newly created resource its `ep` record."""
    await attach_record(session, resource, NAMESPACE_EP, str(resource_id), resource_id)


async def resolve_ref(
    session: AsyncSession, resource: str, ref: RecordRef, loc: Loc | None = None
) -> int:
    """Return the ID of the resource holding a record, or raise `NotFound`."""
    record = await get_record(session, resource, ref.namespace, ref.key)
    if record is None:
        msg = f"No {resource} holds the record {ref.namespace}/{ref.key}"
        raise NotFound(msg, loc=loc)
    return record.resource_id


async def records_for(
    session: AsyncSession, resource: str, resource_ids: Sequence[int]
) -> dict[int, list[Record]]:
    """Return the records of several resources, keyed by resource ID."""
    records: dict[int, list[Record]] = defaultdict(list)
    if not resource_ids:
        return records
    stmt = (
        select(Record)
        .where(Record.resource == resource, Record.resource_id.in_(resource_ids))
        .order_by(Record.namespace, Record.key)
    )
    for record in await session.scalars(stmt):
        records[record.resource_id].append(record)
    return records
