"""Bodies: reading, writing and merging them by record key."""

from collections.abc import Mapping, Sequence
from typing import Any

from rigour.langs import LangStr
from sqlalchemy import ColumnElement, select
from sqlalchemy.ext.asyncio import AsyncConnection

from cadre.exc import Conflict, InvalidWrite
from cadre.logic import coded
from cadre.logic.fact import facts_of, save_with_facts
from cadre.logic.merge import merge_by_refs, resolve_target
from cadre.logic.operation import Operation
from cadre.logic.reconcile import index_body, reconcile_rows
from cadre.logic.record import (
    delete_resource,
    get_resource,
    get_resource_by_key,
    page_resources,
    records_for,
    resolve_ref,
    resolve_refs,
)
from cadre.logic.territory import expand_territories
from cadre.logic.text import pick_label
from cadre.model import Body, body_table, body_type_table, territory_table
from cadre.shapes.body import BodyDetail, BodyHit, BodyRead, BodyWrite
from cadre.shapes.common import RecordRef
from cadre.shapes.reconcile import ReconcileQuery

RESOURCE = body_table.name


async def get_body(conn: AsyncConnection, body_id: int) -> Body:
    return Body(**await get_resource(conn, body_table, body_id))


async def get_body_by_key(conn: AsyncConnection, namespace: str, key: str) -> Body:
    return Body(**await get_resource_by_key(conn, body_table, namespace, key))


async def list_bodies(
    conn: AsyncConnection,
    limit: int,
    offset: int,
    territories: list[int] | None = None,
    body_types: list[str] | None = None,
    parents: list[int] | None = None,
) -> tuple[list[Body], int]:
    """List bodies, optionally filtered by territory, body type and parent.

    Several values of one filter widen the match; different filters narrow it.
    """
    conditions: list[ColumnElement[bool]] = []
    if territories:
        conditions.append(body_table.c.territory_id.in_(territories))
    if body_types:
        conditions.append(body_table.c.body_type_code.in_(body_types))
    if parents:
        conditions.append(body_table.c.parent_id.in_(parents))
    rows, total = await page_resources(conn, body_table, conditions, limit, offset)
    return [Body(**row) for row in rows], total


async def write_body(
    conn: AsyncConnection,
    namespace: str,
    key: str,
    data: BodyWrite,
    op: Operation,
) -> tuple[Body, bool]:
    """Create or update the body holding a record; returns it and whether created.

    Only the fields the write gives are changed.
    """
    existing_id, _ = await resolve_target(
        conn, body_table, namespace, key, data.same_as, op, check_before=check_merge
    )
    columns = data.given(creating=existing_id is None)
    refs = {
        "territory": (territory_table.name, "territory_id"),
        "seat": (territory_table.name, "seat_id"),
        "parent": (RESOURCE, "parent_id"),
    }
    await resolve_refs(conn, columns, refs)
    if existing_id is not None and columns.get("parent_id") is not None:
        await check_parent_not_below(conn, existing_id, columns["parent_id"])
    await coded.check_codes(conn, columns, {"body_type_code": body_type_table})
    row, created = await save_with_facts(
        conn,
        body_table,
        existing_id,
        columns,
        namespace,
        key,
        data.same_as,
        data.facts,
        op,
        pick=pick_body_columns,
    )
    await index_body(conn, row["id"])
    return Body(**row), created


def pick_body_columns(
    facts: Mapping[str, Sequence[LangStr]], columns: Mapping[str, Any]
) -> dict[str, Any]:
    """Pick a body's label from its names when it has none."""
    if columns.get("label") is not None:
        return {}
    label = pick_label(facts.get("name", []), facts.get("alias", []))
    if label is None:
        msg = "A body needs a label, or a name or alias fact to pick one from"
        raise InvalidWrite(msg, loc=("body", "label"))
    return {"label": label}


async def read_bodies(conn: AsyncConnection, bodies: list[Body]) -> list[BodyRead]:
    """Build read shapes for several bodies with one query for their records."""
    records = await records_for(conn, RESOURCE, [b.id for b in bodies])
    return [BodyRead.of(b, records[b.id]) for b in bodies]


async def reconcile_bodies(
    conn: AsyncConnection, query: ReconcileQuery
) -> tuple[list[BodyHit], int]:
    """Rank bodies against the query; returns one page of hits and the total."""
    like = None
    if query.like is not None:
        like = str(await resolve_ref(conn, RESOURCE, query.like, ("body", "like")))
    scope = await expand_territories(conn, query.territory, query.territory_scope)
    rows, scores, total = await reconcile_rows(conn, body_table, query, scope, like)
    reads = await read_bodies(conn, [Body(**row) for row in rows])
    return [BodyHit(**r.model_dump(), score=scores[str(r.id)]) for r in reads], total


async def read_body(conn: AsyncConnection, body: Body) -> BodyDetail:
    """Build the read shape of one body, with its live facts."""
    read = (await read_bodies(conn, [body]))[0]
    facts = await facts_of(conn, RESOURCE, body.id)
    return BodyDetail(**read.model_dump(), facts=facts)


async def delete_body(conn: AsyncConnection, body_id: int, op: Operation) -> None:
    """Delete a body and its records, unless something still refers to it."""
    await delete_resource(conn, body_table, body_id, op)


async def merge_bodies(
    conn: AsyncConnection, refs: Sequence[RecordRef], op: Operation
) -> Body:
    """Merge the bodies holding the records into one; returns the survivor."""
    survivor = await merge_by_refs(conn, body_table, refs, op, check_before=check_merge)
    await index_body(conn, survivor)
    return Body(**await get_resource(conn, body_table, survivor))


async def check_merge(conn: AsyncConnection, ids: Sequence[int]) -> None:
    """Refuse to merge a body with one above it, such as a committee with its chamber.

    Repointing the loser's children would put the survivor below itself.
    """
    for body_id in ids:
        above = await bodies_above(conn, body_id) & set(ids)
        if above:
            raise Conflict(f"Body {min(above)} is above body {body_id}")


async def bodies_above(conn: AsyncConnection, body_id: int) -> set[int]:
    """Return the ids of every body above one, its parent's parent and so on.

    One query; the walk stops at a repeat, so a cycle in stored data still returns.
    """
    table = body_table
    first = select(table.c.parent_id).where(
        table.c.id == body_id, table.c.parent_id.is_not(None)
    )
    up = first.cte(recursive=True)
    step = select(table.c.parent_id).where(
        table.c.id == up.c.parent_id, table.c.parent_id.is_not(None)
    )
    up = up.union(step)
    return set((await conn.scalars(select(up.c.parent_id))).all())


async def check_parent_not_below(
    conn: AsyncConnection, body_id: int, parent_id: int
) -> None:
    """Raise `InvalidWrite` if the parent is the body itself or below it."""
    if parent_id == body_id or body_id in await bodies_above(conn, parent_id):
        msg = f"Body {parent_id} is the body itself or below it"
        raise InvalidWrite(msg, loc=("body", "parent"))
