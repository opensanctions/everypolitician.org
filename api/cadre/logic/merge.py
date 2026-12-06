"""Merging resources of one type into one, and the write-time merge of `same_as`.

The resource with the lowest id survives. The records of the others move to it, so
their facts and the tenure ends that name them follow with no change; rows that name
a loser by id are repointed; each loser becomes a tombstone pointing at the survivor.
The judgement that two resources are one is a job's or a person's; the checks here
only keep apart what a rule says is distinct. Merges are logged, not yet audited.
"""

from collections.abc import Callable, Coroutine, Sequence
from itertools import combinations
from typing import Any

from sqlalchemy import (
    Column,
    ColumnElement,
    PrimaryKeyConstraint,
    Table,
    UniqueConstraint,
    delete,
    select,
    tuple_,
    update,
)
from sqlalchemy.ext.asyncio import AsyncConnection

from cadre.exc import Conflict, NotFound
from cadre.keys import NAMESPACE_EP, validate_record_key
from cadre.logic.coded import noun, referring_columns
from cadre.logic.record import mark_changed, resolve_records, resolve_ref
from cadre.logs import get_logger
from cadre.model import (
    Tenure,
    body_table,
    compatible_dates,
    person_table,
    position_successor_table,
    position_table,
    record_table,
    tenure_table,
    territory_table,
)
from cadre.shapes.common import RecordRef

log = get_logger(__name__)

NAMESPACE_RIGOUR = "rigour"
# Columns a merge never copies from the loser.
OWN = frozenset({"id", "merged_into_id", "created_at", "updated_at", "changed_at"})


async def resolve_target(
    conn: AsyncConnection,
    table: Table,
    namespace: str,
    key: str,
    same_as: Sequence[RecordRef],
) -> int | None:
    """Return the id of the resource a write addresses, or None to create one.

    The path key and every `same_as` ref are resolved together: none held creates,
    one resource is the target, several are merged first and the survivor is the
    target. A key in the `ep` namespace is one of the application's own ids and must
    already exist.
    """
    validate_record_key(namespace, key, loc=("path",))
    for i, ref in enumerate(same_as):
        validate_record_key(ref.namespace, ref.key, loc=("body", "same_as", i))
    path = RecordRef(namespace=namespace, key=key)
    held = await resolve_records(conn, table.name, [path, *same_as])
    if (namespace, key) not in held and namespace == NAMESPACE_EP:
        raise NotFound(f"No {noun(table)} with id {key}", loc=("path",))
    ids = sorted(set(held.values()))
    if not ids:
        return None
    return await merge_resources(conn, table, ids)


async def merge_by_refs(
    conn: AsyncConnection, table: Table, refs: Sequence[RecordRef]
) -> int:
    """Merge the resources holding the records; returns the survivor's id."""
    ids: list[int] = []
    for i, ref in enumerate(refs):
        loc = ("body", "records", i)
        ids.append(await resolve_ref(conn, table.name, ref, loc))
    return await merge_resources(conn, table, ids)


async def merge_resources(
    conn: AsyncConnection, table: Table, ids: Sequence[int]
) -> int:
    """Merge the resources into the one with the lowest id; returns that id.

    One id, or several naming one resource, is a no-op. A rule that keeps two of the
    resources distinct refuses the whole merge with `Conflict`.
    """
    distinct = sorted(set(ids))
    survivor, losers = distinct[0], distinct[1:]
    if not losers:
        return survivor
    check = CHECKS.get(table.name)
    if check is not None:
        await check(conn, distinct)
    for loser in losers:
        await merge_into(conn, table, survivor, loser)
    return survivor


async def merge_into(
    conn: AsyncConnection, table: Table, survivor: int, loser: int
) -> None:
    resource = table.name
    moved = (
        update(record_table)
        .where(
            record_table.c.resource == resource,
            record_table.c.resource_id == loser,
        )
        .values(resource_id=survivor)
        .returning(record_table.c.namespace, record_table.c.key)
    )
    records = [f"{r.namespace}/{r.key}" for r in await conn.execute(moved)]
    await fill_columns(conn, table, survivor, loser)
    await repoint_references(conn, table, loser, survivor)
    tombstone = update(table).where(table.c.id == loser).values(merged_into_id=survivor)
    await conn.execute(tombstone)
    await mark_changed(conn, table, [survivor])
    log.info(
        "Merged", resource=resource, survivor=survivor, loser=loser, records=records
    )


async def fill_columns(
    conn: AsyncConnection, table: Table, survivor: int, loser: int
) -> None:
    """Fill the survivor's null columns from the loser; its own values stay.

    A unique column, a territory's code, moves rather than copies: the loser releases
    it first.
    """
    stmt = select(table).where(table.c.id.in_([survivor, loser]))
    rows = {row.id: row._mapping for row in await conn.execute(stmt)}
    kept, gone = rows[survivor], rows[loser]
    fill = {
        c.name: gone[c.name]
        for c in table.columns
        if c.name not in OWN and kept[c.name] is None and gone[c.name] is not None
    }
    if not fill:
        return
    released = {name: None for name in fill if table.c[name].unique}
    if released:
        await conn.execute(update(table).where(table.c.id == loser).values(**released))
    await conn.execute(update(table).where(table.c.id == survivor).values(**fill))


async def repoint_references(
    conn: AsyncConnection, table: Table, loser: int, survivor: int
) -> None:
    """Point every row that names the loser by id at the survivor.

    That covers the loser's children, a position's links and pages, and the tombstones
    of earlier merges into the loser, which so stay one hop from their survivor.
    """
    for column in referring_columns(table, cascading=True):
        await drop_collisions(conn, column, loser, survivor)
        stmt = update(column.table).where(column == loser).values({column: survivor})
        await conn.execute(stmt)


async def drop_collisions(
    conn: AsyncConnection, column: Column[Any], loser: int, survivor: int
) -> None:
    """Delete the loser's rows the survivor already has under a unique constraint.

    A successor link both positions carry, or a page both hold at one URL, would
    collide once repointed; the survivor's row wins.
    """
    other = column.table
    for constraint in other.constraints:
        if not isinstance(constraint, UniqueConstraint | PrimaryKeyConstraint):
            continue
        if not any(c is column for c in constraint.columns):
            continue
        rest = [c for c in constraint.columns if c is not column]
        condition: ColumnElement[bool]
        if rest:
            held = select(*rest).where(column == survivor)
            condition = tuple_(*rest).in_(held)
        else:
            condition = select(column).where(column == survivor).exists()
        await conn.execute(delete(other).where(column == loser, condition))


async def check_hierarchy(
    conn: AsyncConnection, table: Table, ids: Sequence[int]
) -> None:
    """Refuse to merge a resource with one of its ancestors.

    Repointing the loser's children would make the survivor its own ancestor.
    """
    for start in ids:
        current, seen = start, {start}
        while True:
            stmt = select(table.c.parent_id).where(table.c.id == current)
            parent = await conn.scalar(stmt)
            if parent is None or parent in seen:
                break
            if parent in ids:
                what = noun(table)
                msg = f"{what.capitalize()} {parent} is an ancestor of {what} {start}"
                raise Conflict(msg)
            seen.add(parent)
            current = parent


async def check_territories(conn: AsyncConnection, ids: Sequence[int]) -> None:
    await check_hierarchy(conn, territory_table, ids)
    stmt = (
        select(record_table.c.resource_id)
        .where(
            record_table.c.resource == territory_table.name,
            record_table.c.namespace == NAMESPACE_RIGOUR,
            record_table.c.resource_id.in_(ids[1:]),
        )
        .limit(1)
    )
    rigour = await conn.scalar(stmt)
    if rigour is not None:
        msg = f"Territory {rigour} is one of rigour's and is never merged away"
        raise Conflict(msg)


async def check_bodies(conn: AsyncConnection, ids: Sequence[int]) -> None:
    await check_hierarchy(conn, body_table, ids)


async def check_positions(conn: AsyncConnection, ids: Sequence[int]) -> None:
    table = position_successor_table
    stmt = (
        select(table.c.predecessor_id, table.c.successor_id)
        .where(table.c.predecessor_id.in_(ids), table.c.successor_id.in_(ids))
        .limit(1)
    )
    link = (await conn.execute(stmt)).first()
    if link is not None:
        msg = f"Position {link.successor_id} succeeds position {link.predecessor_id}"
        raise Conflict(msg)


async def check_tenures(conn: AsyncConnection, ids: Sequence[int]) -> None:
    stmt = select(tenure_table).where(tenure_table.c.id.in_(ids))
    tenures = [Tenure(**row._mapping) for row in await conn.execute(stmt)]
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
    ends = {
        (
            persons.get((t.person_namespace, t.person_key)),
            positions.get((t.position_namespace, t.position_key)),
        )
        for t in tenures
    }
    if len(ends) > 1:
        raise Conflict("The tenures name different persons or positions")
    for a, b in combinations(tenures, 2):
        if not compatible_dates(a, b):
            msg = f"Tenure {a.id} and tenure {b.id} have contradicting dates"
            raise Conflict(msg)


Check = Callable[[AsyncConnection, Sequence[int]], Coroutine[Any, Any, None]]
# The rules that keep resources distinct, by resource; the ids come sorted, so the
# first is the survivor.
CHECKS: dict[str, Check] = {
    territory_table.name: check_territories,
    body_table.name: check_bodies,
    position_table.name: check_positions,
    tenure_table.name: check_tenures,
}
