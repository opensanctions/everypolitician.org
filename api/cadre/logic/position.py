"""Positions: reading, writing, merging and deleting them by record key."""

from collections.abc import Mapping, Sequence
from functools import partial
from typing import Any

from rigour.langs import LangStr
from sqlalchemy import ColumnElement, delete, func, select
from sqlalchemy.ext.asyncio import AsyncConnection

from cadre.exc import Conflict, InvalidWrite, NotFound
from cadre.keys import NAMESPACE_EP
from cadre.logic import coded
from cadre.logic.fact import add_facts, facts_of, retire_derived_facts, save_with_facts
from cadre.logic.merge import merge_by_refs, resolve_target
from cadre.logic.operation import Operation
from cadre.logic.reconcile import index_position, reconcile_rows
from cadre.logic.record import (
    delete_resource,
    get_resource,
    get_resource_by_key,
    mark_changed,
    page_resources,
    records_for,
    resolve_ref,
    resolve_refs,
    update_resource,
)
from cadre.logic.territory import (
    expand_territories,
    territory_chain,
    territory_facts,
)
from cadre.logic.text import pick_label
from cadre.model import (
    Position,
    PositionSuccessor,
    Status,
    Territory,
    body_table,
    position_successor_table,
    position_table,
    position_type_table,
    territory_table,
)
from cadre.shapes.common import RecordRef
from cadre.shapes.position import (
    PositionDetail,
    PositionHit,
    PositionRead,
    PositionWrite,
    SuccessorWrite,
)
from cadre.shapes.reconcile import ReconcileQuery

RESOURCE = position_table.name
# How many positions the status sweep reads at once.
SWEEP_BATCH = 1000


async def get_position(conn: AsyncConnection, position_id: int) -> Position:
    return Position(**await get_resource(conn, position_table, position_id))


async def get_position_by_key(
    conn: AsyncConnection, namespace: str, key: str
) -> Position:
    return Position(**await get_resource_by_key(conn, position_table, namespace, key))


async def list_positions(
    conn: AsyncConnection,
    limit: int,
    offset: int,
    territories: list[int] | None = None,
    bodies: list[int] | None = None,
    position_types: list[str] | None = None,
    aligned: bool | None = None,
) -> tuple[list[Position], int]:
    """List positions, optionally filtered by territory, body, type and alignment.

    Several values of one filter widen the match; different filters narrow it.
    `aligned` keeps the positions that have a type, or with false those that do not.
    """
    table = position_table
    conditions: list[ColumnElement[bool]] = []
    if territories:
        conditions.append(table.c.territory_id.in_(territories))
    if bodies:
        conditions.append(table.c.body_id.in_(bodies))
    if position_types:
        conditions.append(table.c.position_type_code.in_(position_types))
    if aligned is not None:
        type_code = table.c.position_type_code
        conditions.append(type_code.is_not(None) if aligned else type_code.is_(None))
    rows, total = await page_resources(conn, table, conditions, limit, offset)
    return [Position(**row) for row in rows], total


async def write_position(
    conn: AsyncConnection,
    namespace: str,
    key: str,
    data: PositionWrite,
    op: Operation,
) -> tuple[Position, bool]:
    """Create or update the position holding a record; returns it and whether created.

    Only the fields the write gives are changed, so a crawler re-sending a position
    leaves the type an alignment set alone. A write that leaves the territory empty
    takes the body's. A position in a historical territory is historical whatever
    the write says. The operation's account authors the facts derived from the
    territory.
    """
    existing_id, _ = await resolve_target(
        conn,
        position_table,
        namespace,
        key,
        data.same_as,
        op,
        check_before=check_merge,
    )
    stored = None if existing_id is None else await get_position(conn, existing_id)
    columns = data.given(creating=existing_id is None)
    refs = {
        "territory": (territory_table.name, "territory_id"),
        "body": (body_table.name, "body_id"),
    }
    await resolve_refs(conn, columns, refs)
    if "territory_id" in columns and columns["territory_id"] is None:
        body_id = columns.get("body_id")
        if "body_id" not in columns and stored is not None:
            body_id = stored.body_id
        if body_id is None:
            msg = "A position needs a territory, or a body to take it from"
            raise InvalidWrite(msg, loc=("body", "territory"))
        columns["territory_id"] = await body_territory(conn, body_id)
    await coded.check_codes(conn, columns, {"position_type_code": position_type_table})
    territory_id: int = (
        columns["territory_id"]
        if stored is None
        else columns.get("territory_id", stored.territory_id)
    )
    chain = await territory_chain(conn, territory_id)
    row, created = await save_with_facts(
        conn,
        position_table,
        existing_id,
        columns,
        namespace,
        key,
        data.same_as,
        data.facts,
        op,
        pick=partial(pick_position_columns, historical=chain_is_historical(chain)),
    )
    position = Position(**row)
    if stored is None or stored.territory_id != position.territory_id:
        await derive_territory_facts(conn, position, op.account.id, chain)
    else:
        await drop_merged_derived_facts(conn, position.id)
    await index_position(conn, position.id)
    return await get_position(conn, position.id), created


def chain_is_historical(chain: Sequence[Territory]) -> bool:
    """Tell whether a territory chain holds a historical territory at any depth."""
    return any(t.status == Status.historical for t in chain)


async def in_historical_territory(conn: AsyncConnection, position_id: int) -> bool:
    """Tell whether a position's territory, or one above it, is historical."""
    position = await get_position(conn, position_id)
    return chain_is_historical(await territory_chain(conn, position.territory_id))


async def body_territory(conn: AsyncConnection, body_id: int) -> int:
    stmt = select(body_table.c.territory_id).where(body_table.c.id == body_id)
    return int((await conn.execute(stmt)).scalar_one())


async def derive_territory_facts(
    conn: AsyncConnection, position: Position, author: int, chain: Sequence[Territory]
) -> None:
    """Replace a position's derived facts with those of its territory chain.

    For the write that sets or moves the territory. The facts sit on the position's
    own `ep` record, so no source's record carries them.
    """
    await retire_derived_facts(conn, position_table, position.id)
    rows = territory_facts(chain)
    record = {"resource": RESOURCE, "namespace": NAMESPACE_EP, "key": str(position.id)}
    await add_facts(conn, record, rows, author)
    await mark_changed(conn, position_table, [position.id])


async def drop_merged_derived_facts(conn: AsyncConnection, position_id: int) -> None:
    """Retire the derived facts a merge brought along on the losers' records.

    The survivor's territory stands, so its own record's derived facts stay.
    """
    own = (NAMESPACE_EP, str(position_id))
    if await retire_derived_facts(conn, position_table, position_id, keep=own):
        await mark_changed(conn, position_table, [position_id])


def pick_position_columns(
    facts: Mapping[str, Sequence[LangStr]], columns: Mapping[str, Any], historical: bool
) -> dict[str, Any]:
    """Pick a position's label when it has none, and its status from its territory.

    `historical` says whether the territory chain holds a historical territory; bind
    it with `functools.partial` to pass this as a `Pick`. It makes the position
    historical whatever was written; otherwise the status stands as written.
    """
    picked: dict[str, Any] = {}
    if historical:
        picked["status"] = Status.historical.value
    if columns.get("label") is None:
        label = pick_label(facts.get("name", []), facts.get("alias", []))
        if label is None:
            msg = "A position needs a label, or a name or alias fact to pick one from"
            raise InvalidWrite(msg, loc=("body", "label"))
        picked["label"] = label
    return picked


async def refresh_position_statuses(conn: AsyncConnection) -> int:
    """Make every live position in a historical territory historical.

    For `cadre reprocess`: a territory write does not touch the positions below it,
    so a territory that becomes historical is only carried into them here. The
    sweep never moves a position out of `historical`, since the status written
    before it is not kept. Returns how many positions changed.
    """
    changed = 0
    after = 0
    while True:
        stmt = (
            select(position_table)
            .where(
                position_table.c.id > after,
                position_table.c.merged_into_id.is_(None),
                position_table.c.status != Status.historical.value,
            )
            .order_by(position_table.c.id)
            .limit(SWEEP_BATCH)
        )
        positions = [Position(**row._mapping) for row in await conn.execute(stmt)]
        if not positions:
            return changed
        for position in positions:
            chain = await territory_chain(conn, position.territory_id)
            if chain_is_historical(chain):
                values = {
                    "status": Status.historical.value,
                    "changed_at": func.now(),
                }
                await update_resource(conn, position_table, position.id, values)
                changed += 1
        after = positions[-1].id


async def delete_position(
    conn: AsyncConnection, position_id: int, op: Operation
) -> None:
    """Delete a position and its records, unless something still refers to it."""
    await delete_resource(conn, position_table, position_id, op)


async def merge_positions(
    conn: AsyncConnection, refs: Sequence[RecordRef], op: Operation
) -> Position:
    """Merge the positions holding the records into one; returns the survivor."""
    survivor = await merge_by_refs(
        conn, position_table, refs, op, check_before=check_merge
    )
    await drop_merged_derived_facts(conn, survivor)
    await index_position(conn, survivor)
    return await get_position(conn, survivor)


async def read_positions(
    conn: AsyncConnection, positions: list[Position]
) -> list[PositionRead]:
    """Build read shapes for several positions with one query for their records."""
    records = await records_for(conn, RESOURCE, [p.id for p in positions])
    return [PositionRead.of(p, records[p.id]) for p in positions]


async def reconcile_positions(
    conn: AsyncConnection, query: ReconcileQuery
) -> tuple[list[PositionHit], int]:
    """Rank positions against the query; returns one page of hits and the total."""
    like = None
    if query.like is not None:
        like = str(await resolve_ref(conn, RESOURCE, query.like, ("body", "like")))
    scope = await expand_territories(conn, query.territory, query.territory_scope)
    rows, scores, total = await reconcile_rows(conn, position_table, query, scope, like)
    reads = await read_positions(conn, [Position(**row) for row in rows])
    hits = [PositionHit(**r.model_dump(), score=scores[str(r.id)]) for r in reads]
    return hits, total


async def read_position(conn: AsyncConnection, position: Position) -> PositionDetail:
    """Build the read shape of one position, with its live facts."""
    read = (await read_positions(conn, [position]))[0]
    facts = await facts_of(conn, RESOURCE, position.id)
    return PositionDetail(**read.model_dump(), facts=facts)


async def write_successor(
    conn: AsyncConnection,
    namespace: str,
    key: str,
    data: SuccessorWrite,
    op: Operation,
) -> tuple[PositionSuccessor, bool]:
    """Link a position to the one that replaced it; returns the link and if it is new.

    The pair addresses the link, so a repeated write changes only the fields it gives.
    """
    predecessor = await get_position_by_key(conn, namespace, key)
    loc = ("body", "successor")
    successor_id = await resolve_ref(conn, RESOURCE, data.successor, loc)
    if successor_id == predecessor.id:
        raise InvalidWrite("A position cannot be its own successor", loc=loc)
    pair = {"predecessor_id": predecessor.id, "successor_id": successor_id}
    table = position_successor_table
    row, created, changed = await coded.upsert_by(conn, table, pair, data)
    if changed:
        await mark_changed(conn, position_table, [predecessor.id, successor_id])
        op.touch(RESOURCE, predecessor.id)
    return PositionSuccessor(**row), created


async def list_successors(
    conn: AsyncConnection, position_id: int
) -> list[PositionSuccessor]:
    """List the links to the positions that replaced this one."""
    table = position_successor_table
    await get_position(conn, position_id)
    stmt = (
        select(table)
        .where(table.c.predecessor_id == position_id)
        .order_by(table.c.successor_id)
    )
    return [PositionSuccessor(**row._mapping) for row in await conn.execute(stmt)]


async def list_predecessors(
    conn: AsyncConnection, position_id: int
) -> list[PositionSuccessor]:
    """List the links to the positions this one replaced."""
    table = position_successor_table
    await get_position(conn, position_id)
    stmt = (
        select(table)
        .where(table.c.successor_id == position_id)
        .order_by(table.c.predecessor_id)
    )
    return [PositionSuccessor(**row._mapping) for row in await conn.execute(stmt)]


async def delete_successor(
    conn: AsyncConnection, position_id: int, successor_id: int, op: Operation
) -> None:
    table = position_successor_table
    stmt = (
        delete(table)
        .where(
            table.c.predecessor_id == position_id,
            table.c.successor_id == successor_id,
        )
        .returning(table.c.predecessor_id)
    )
    if (await conn.execute(stmt)).one_or_none() is None:
        msg = f"Position {successor_id} is not a successor of position {position_id}"
        raise NotFound(msg)
    await mark_changed(conn, position_table, [position_id, successor_id])
    op.touch(RESOURCE, position_id)


async def check_merge(conn: AsyncConnection, ids: Sequence[int]) -> None:
    """Refuse to merge a position with its successor, a position distinct by rule."""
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
