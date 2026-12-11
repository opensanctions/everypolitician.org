"""Merging resources of one type into one, and the write-time merge of `same_as`.

The resource with the lowest id survives. The records of the others move to it, so
their facts and the tenure ends that name them follow with no change; rows that name
a loser by id are repointed; each loser becomes a tombstone pointing at the survivor.
The judgement that two resources are one is a job's or a person's; the rules each
resource module passes in only keep apart what a rule says is distinct, checked before
anything moves and again on the survivor, in the transaction that a refusal rolls
back. The operation behind a merge records the records it moved and the resources it
tombstoned, for the call's audit event.
"""

from collections.abc import Awaitable, Callable, Sequence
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

from cadre.exc import NotFound
from cadre.keys import NAMESPACE_EP, validate_record_key
from cadre.logic.coded import drop_index_row, noun, referring_columns
from cadre.logic.operation import Operation
from cadre.logic.record import mark_changed, resolve_records, resolve_ref
from cadre.logs import get_logger
from cadre.model import record_table
from cadre.shapes.common import RecordRef

log = get_logger(__name__)

# Columns a merge never copies from the loser.
OWN = frozenset({"id", "merged_into_id", "created_at", "updated_at", "changed_at"})

# A resource's rule, raising `Conflict` to refuse a merge: before anything moves, on the
# ids sorted so the first is the survivor; after, on the survivor's id.
CheckBefore = Callable[[AsyncConnection, Sequence[int]], Awaitable[None]]
CheckAfter = Callable[[AsyncConnection, int], Awaitable[None]]
NOTHING: frozenset[str] = frozenset()


async def resolve_target(
    conn: AsyncConnection,
    table: Table,
    namespace: str,
    key: str,
    same_as: Sequence[RecordRef],
    op: Operation,
    *,
    check_before: CheckBefore | None = None,
    check_after: CheckAfter | None = None,
    never_filled: frozenset[str] = NOTHING,
) -> tuple[int | None, bool]:
    """Return the id of the resource a write addresses, or None to create one.

    The path key and every `same_as` ref are resolved together: none held creates,
    one resource is the target, several are merged first and the survivor is the
    target. The second value says whether a merge happened, for a writer whose
    derived state the losers moved. A key in the `ep` namespace is one of the
    application's own ids and must already exist.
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
        return None, False
    survivor = await merge_resources(
        conn,
        table,
        ids,
        op,
        check_before=check_before,
        check_after=check_after,
        never_filled=never_filled,
    )
    return survivor, len(ids) > 1


async def merge_by_refs(
    conn: AsyncConnection,
    table: Table,
    refs: Sequence[RecordRef],
    op: Operation,
    *,
    check_before: CheckBefore | None = None,
    check_after: CheckAfter | None = None,
    never_filled: frozenset[str] = NOTHING,
) -> int:
    """Merge the resources holding the records; returns the survivor's id."""
    ids: list[int] = []
    for i, ref in enumerate(refs):
        loc = ("body", "records", i)
        ids.append(await resolve_ref(conn, table.name, ref, loc))
    survivor = await merge_resources(
        conn,
        table,
        ids,
        op,
        check_before=check_before,
        check_after=check_after,
        never_filled=never_filled,
    )
    op.touch(table.name, survivor)
    return survivor


async def merge_resources(
    conn: AsyncConnection,
    table: Table,
    ids: Sequence[int],
    op: Operation | None,
    *,
    check_before: CheckBefore | None = None,
    check_after: CheckAfter | None = None,
    never_filled: frozenset[str] = NOTHING,
) -> int:
    """Merge the resources into the one with the lowest id; returns that id.

    One id, or several naming one resource, is a no-op. A rule that keeps two of the
    resources distinct, or that the merged survivor would break, refuses the whole
    merge with `Conflict`. `never_filled` names the columns whose null is a value of
    its own, which the loser never fills. Reprocessing merges without an operation.
    """
    distinct = sorted(set(ids))
    survivor, losers = distinct[0], distinct[1:]
    if not losers:
        return survivor
    if check_before is not None:
        await check_before(conn, distinct)
    for loser in losers:
        await merge_into(conn, table, survivor, loser, never_filled, op)
    if check_after is not None:
        await check_after(conn, survivor)
    return survivor


async def merge_into(
    conn: AsyncConnection,
    table: Table,
    survivor: int,
    loser: int,
    never_filled: frozenset[str],
    op: Operation | None,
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
    records = [(r.namespace, r.key) for r in await conn.execute(moved)]
    await fill_columns(conn, table, survivor, loser, never_filled)
    await repoint_references(conn, table, loser, survivor)
    tombstone = update(table).where(table.c.id == loser).values(merged_into_id=survivor)
    await conn.execute(tombstone)
    await drop_index_row(conn, resource, str(loser))
    await mark_changed(conn, table, [survivor])
    if op is not None:
        op.touch(resource, survivor)
        op.touch(resource, loser)
        for namespace, key in records:
            op.move(namespace, key, loser, survivor)
    log.info(
        "Merged",
        resource=resource,
        survivor=survivor,
        loser=loser,
        records=[f"{namespace}/{key}" for namespace, key in records],
    )


async def fill_columns(
    conn: AsyncConnection,
    table: Table,
    survivor: int,
    loser: int,
    never_filled: frozenset[str],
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
        if c.name not in OWN | never_filled
        and kept[c.name] is None
        and gone[c.name] is not None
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
