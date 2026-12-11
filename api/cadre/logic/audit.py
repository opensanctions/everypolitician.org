"""Reading the audit log: the history of one resource, and events by id."""

from collections import defaultdict
from collections.abc import Sequence

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncConnection

from cadre.model import AuditEvent, audit_event_table, audit_resource_table
from cadre.shapes.audit import EventRead, MovedRecord, TouchedResource


async def read_history(
    conn: AsyncConnection, resource: str, ref: str, limit: int, offset: int
) -> tuple[list[EventRead], int]:
    """Return one page of the events that touched a resource, newest first, and the total.

    A tombstone's history is its own: the events of the survivor it merged into are not
    part of it, and the merge itself appears in both.
    """
    touched = select(audit_resource_table.c.event_id).where(
        audit_resource_table.c.resource == resource,
        audit_resource_table.c.ref == ref,
    )
    total = await conn.scalar(select(func.count()).select_from(touched.subquery()))
    stmt = (
        touched.order_by(audit_resource_table.c.event_id.desc())
        .limit(limit)
        .offset(offset)
    )
    ids = list((await conn.scalars(stmt)).all())
    return await read_events(conn, ids), total or 0


async def read_events(conn: AsyncConnection, ids: Sequence[int]) -> list[EventRead]:
    """Return the events with these ids, newest first, with the resources they touched."""
    if not ids:
        return []
    stmt = (
        select(audit_event_table)
        .where(audit_event_table.c.id.in_(ids))
        .order_by(audit_event_table.c.id.desc())
    )
    events = [AuditEvent(**row._mapping) for row in await conn.execute(stmt)]
    resources: dict[int, list[TouchedResource]] = defaultdict(list)
    stmt = (
        select(audit_resource_table)
        .where(audit_resource_table.c.event_id.in_(ids))
        .order_by(audit_resource_table.c.resource, audit_resource_table.c.ref)
    )
    for row in await conn.execute(stmt):
        touch = TouchedResource(resource=row.resource, ref=row.ref)
        resources[row.event_id].append(touch)
    return [
        EventRead(
            **event.model_dump(exclude={"moved"}),
            moved=[MovedRecord(**m) for m in event.moved or []],
            resources=resources[event.id],
        )
        for event in events
    ]
