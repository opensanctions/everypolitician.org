"""Tenures: reading, writing, merging and deleting them by record key.

A tenure names its person and position by records, resolved through the record table
on every read, so a merge that moves the records moves the tenure with no update.
"""

from collections.abc import Sequence
from itertools import combinations
from typing import Any

from sqlalchemy import ColumnElement, select, tuple_
from sqlalchemy.ext.asyncio import AsyncConnection

from cadre.exc import Conflict
from cadre.logic import dates
from cadre.logic.fact import facts_of, save_with_facts
from cadre.logic.merge import merge_by_refs, resolve_target
from cadre.logic.record import (
    delete_resource,
    get_resource,
    get_resource_by_key,
    page_resources,
    record_columns,
    records_for,
    resolve_records,
    resolve_ref,
)
from cadre.model import (
    Account,
    Tenure,
    TenureStatus,
    person_table,
    position_table,
    record_table,
    tenure_table,
)
from cadre.shapes.common import RecordRef
from cadre.shapes.tenure import TenureDetail, TenureRead, TenureWrite

RESOURCE = tenure_table.name
# Each end: the field of the write, the resource it names, and its stored columns.
ENDS = {
    "person": (person_table.name, "person_namespace", "person_key"),
    "position": (position_table.name, "position_namespace", "position_key"),
}
# The dates two tenures must agree on to describe one term.
DATED = ("start_date", "end_date", "term_start", "term_end")


def compatible_tenures(a: Tenure, b: Tenure) -> bool:
    """Tell whether two tenures can describe the same term, by their dates.

    Each date is compared with the same date of the other tenure only; the
    declaration date, a day the office was held, never contradicts.
    """
    return all(dates.compatible(getattr(a, n), getattr(b, n)) for n in DATED)


async def get_tenure(conn: AsyncConnection, tenure_id: int) -> Tenure:
    return Tenure(**await get_resource(conn, tenure_table, tenure_id))


async def get_tenure_by_key(conn: AsyncConnection, namespace: str, key: str) -> Tenure:
    return Tenure(**await get_resource_by_key(conn, tenure_table, namespace, key))


async def list_tenures(
    conn: AsyncConnection,
    limit: int,
    offset: int,
    persons: list[int] | None = None,
    positions: list[int] | None = None,
    statuses: list[TenureStatus] | None = None,
) -> tuple[list[Tenure], int]:
    """List tenures, optionally filtered by person, position and status.

    A person or position filter matches the tenures whose end names any record of the
    resource. Several values of one filter widen the match; different filters narrow
    it.
    """
    table = tenure_table
    conditions: list[ColumnElement[bool]] = []
    for ids, (resource, namespace, key) in [
        (persons, ENDS["person"]),
        (positions, ENDS["position"]),
    ]:
        if ids:
            records = record_columns(resource).where(
                record_table.c.resource_id.in_(ids)
            )
            conditions.append(tuple_(table.c[namespace], table.c[key]).in_(records))
    if statuses:
        conditions.append(table.c.status.in_([s.value for s in statuses]))
    rows, total = await page_resources(conn, table, conditions, limit, offset)
    return [Tenure(**row) for row in rows], total


async def write_tenure(
    conn: AsyncConnection,
    namespace: str,
    key: str,
    data: TenureWrite,
    account: Account | None = None,
) -> tuple[Tenure, bool]:
    """Create or update the tenure holding a record; returns it and whether created.

    Each end given must name a record of an existing person or position.
    """
    existing_id = await resolve_target(
        conn, tenure_table, namespace, key, data.same_as, check_before=check_merge
    )
    columns = data.given(creating=existing_id is None)
    await store_ends(conn, columns)
    row, created = await save_with_facts(
        conn,
        tenure_table,
        existing_id,
        columns,
        namespace,
        key,
        data.same_as,
        data.facts,
        account,
    )
    return Tenure(**row), created


async def store_ends(conn: AsyncConnection, columns: dict[str, Any]) -> None:
    """Replace each given end by its namespace and key columns, in place."""
    for field, (resource, namespace, key) in ENDS.items():
        if field in columns:
            ref: RecordRef = columns.pop(field)
            await resolve_ref(conn, resource, ref, loc=("body", field))
            columns[namespace] = ref.namespace
            columns[key] = ref.key


async def delete_tenure(conn: AsyncConnection, tenure_id: int) -> None:
    await delete_resource(conn, tenure_table, tenure_id)


async def merge_tenures(conn: AsyncConnection, refs: Sequence[RecordRef]) -> Tenure:
    """Merge the tenures holding the records into one; returns the survivor."""
    survivor = await merge_by_refs(conn, tenure_table, refs, check_before=check_merge)
    return Tenure(**await get_resource(conn, tenure_table, survivor))


async def read_tenures(
    conn: AsyncConnection, tenures: list[Tenure]
) -> list[TenureRead]:
    """Build read shapes for several tenures, resolving their ends in two queries."""
    records = await records_for(conn, RESOURCE, [t.id for t in tenures])
    ends = await resolve_ends(conn, tenures)
    return [TenureRead.of(t, records[t.id], *ends[t.id]) for t in tenures]


async def read_tenure(conn: AsyncConnection, tenure: Tenure) -> TenureDetail:
    """Build the read shape of one tenure, with its live facts."""
    read = (await read_tenures(conn, [tenure]))[0]
    facts = await facts_of(conn, RESOURCE, tenure.id)
    return TenureDetail(**read.model_dump(), facts=facts)


async def resolve_ends(
    conn: AsyncConnection, tenures: Sequence[Tenure]
) -> dict[int, tuple[int | None, int | None]]:
    """Map each tenure's id to the person and position its ends resolve to.

    Two queries for any number of tenures. An end whose record no resource holds
    resolves to None.
    """
    persons = await resolve_records(
        conn,
        person_table.name,
        [RecordRef(namespace=t.person_namespace, key=t.person_key) for t in tenures],
    )
    positions = await resolve_records(
        conn,
        position_table.name,
        [
            RecordRef(namespace=t.position_namespace, key=t.position_key)
            for t in tenures
        ],
    )
    return {
        t.id: (
            persons.get((t.person_namespace, t.person_key)),
            positions.get((t.position_namespace, t.position_key)),
        )
        for t in tenures
    }


async def check_merge(conn: AsyncConnection, ids: Sequence[int]) -> None:
    """Refuse to merge tenures of different ends, or with contradicting dates."""
    stmt = select(tenure_table).where(tenure_table.c.id.in_(ids))
    tenures = [Tenure(**row._mapping) for row in await conn.execute(stmt)]
    ends = await resolve_ends(conn, tenures)
    if len(set(ends.values())) > 1:
        raise Conflict("The tenures name different persons or positions")
    for a, b in combinations(tenures, 2):
        if not compatible_tenures(a, b):
            msg = f"Tenure {a.id} and tenure {b.id} have contradicting dates"
            raise Conflict(msg)
