"""Territories: reading, writing and merging them by record key."""

from collections.abc import Sequence
from typing import Any, NamedTuple

from rigour.territories import get_territory as get_rigour_territory
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncConnection

from cadre.exc import Conflict, InvalidWrite
from cadre.keys import NAMESPACE_RIGOUR
from cadre.logic.fact import facts_of, save_with_facts
from cadre.logic.merge import merge_by_refs, resolve_target
from cadre.logic.reconcile import index_territory, reconcile_rows
from cadre.logic.record import (
    delete_resource,
    get_resource,
    get_resource_by_key,
    page_resources,
    records_for,
    resolve_records,
    resolve_ref,
    resolve_refs,
)
from cadre.logic.world import bump_world
from cadre.model import (
    Account,
    Level,
    Rank,
    Territory,
    record_table,
    territory_table,
)
from cadre.shapes.common import RecordRef
from cadre.shapes.reconcile import ReconcileQuery, TerritoryScope
from cadre.shapes.territory import (
    TerritoryDetail,
    TerritoryHit,
    TerritoryRead,
    TerritoryWrite,
)

RESOURCE = territory_table.name
# From the widest level down; a territory's level is never above its parent's.
LEVELS = list(Level)
# A null parent marks a root, so a merge never fills it from the loser: that would move
# one of rigour's roots below another territory.
NULL_MEANS_ROOT = frozenset({"parent_id"})


class HierarchyFault(NamedTuple):
    """A rule of the hierarchy a territory breaks, and the field of a write it blames."""

    field: str
    message: str


async def get_territory(conn: AsyncConnection, territory_id: int) -> Territory:
    return Territory(**await get_resource(conn, territory_table, territory_id))


async def get_territory_by_key(
    conn: AsyncConnection, namespace: str, key: str
) -> Territory:
    row = await get_resource_by_key(conn, territory_table, namespace, key)
    return Territory(**row)


async def list_territories(
    conn: AsyncConnection, limit: int, offset: int
) -> tuple[list[Territory], int]:
    rows, total = await page_resources(conn, territory_table, [], limit, offset)
    return [Territory(**row) for row in rows], total


async def write_territory(
    conn: AsyncConnection,
    namespace: str,
    key: str,
    data: TerritoryWrite,
    account: Account | None = None,
) -> tuple[Territory, bool]:
    """Create or update the territory holding a record; returns it and whether created.

    Only the fields the write gives are changed.
    """
    existing_id, _ = await resolve_target(
        conn,
        territory_table,
        namespace,
        key,
        data.same_as,
        check_before=check_merge,
        check_after=check_merged_survivor,
        never_filled=NULL_MEANS_ROOT,
    )
    columns = data.given(creating=existing_id is None)
    await resolve_refs(conn, columns, {"parent": (RESOURCE, "parent_id")})
    if existing_id is not None and columns.get("parent_id") is not None:
        await check_parent_not_below(conn, existing_id, columns["parent_id"])
    if columns.get("code") is not None:
        await check_code_free(conn, columns["code"], existing_id)
    row, created = await save_with_facts(
        conn,
        territory_table,
        existing_id,
        columns,
        namespace,
        key,
        data.same_as,
        data.facts,
        account,
    )
    fault = await find_hierarchy_fault(conn, row["id"])
    if fault is not None:
        raise InvalidWrite(fault.message, loc=("body", fault.field))
    await index_territory(conn, row["id"])
    await bump_world(conn)
    return Territory(**row), created


async def find_hierarchy_fault(
    conn: AsyncConnection, territory_id: int
) -> HierarchyFault | None:
    """Return the first rule of the hierarchy the territory breaks, or None.

    Its level is not above its parent's, no child's level is above its own, and its
    chain ends in a territory rigour knows. Checking one step up and one step down
    keeps the levels in order along every chain. Run after a write and on a merge's
    survivor, the only changes that can break the rules: a territory with children is
    never deleted.
    """
    table = territory_table
    parent = table.alias("parent")
    stmt = (
        select(table.c.level, parent.c.id, parent.c.level)
        .select_from(table.outerjoin(parent, parent.c.id == table.c.parent_id))
        .where(table.c.id == territory_id)
    )
    level, parent_id, parent_level = (await conn.execute(stmt)).one()
    rank = LEVELS.index(Level(level))
    if parent_id is not None and rank < LEVELS.index(Level(parent_level)):
        msg = (
            f"A {level} territory cannot sit below {parent_level} territory {parent_id}"
        )
        return HierarchyFault("parent", msg)
    children = select(table.c.id, table.c.level).where(
        table.c.parent_id == territory_id, table.c.merged_into_id.is_(None)
    )
    for child_id, child_level in await conn.execute(children):
        if LEVELS.index(Level(child_level)) < rank:
            msg = f"Territory {child_id} is {child_level}, above a {level} parent"
            return HierarchyFault("level", msg)
    if not await chain_ends_in_rigour(conn, territory_id):
        msg = (
            f"Territory {territory_id} has no rigour territory at the top of its chain"
        )
        return HierarchyFault("parent", msg)
    return None


async def chain_ends_in_rigour(conn: AsyncConnection, territory_id: int) -> bool:
    """Tell whether the top of the territory's chain holds a record rigour knows."""
    chain = {territory_id} | await territories_above(conn, territory_id)
    stmt = select(record_table.c.key).where(
        record_table.c.resource == RESOURCE,
        record_table.c.namespace == NAMESPACE_RIGOUR,
        record_table.c.resource_id.in_(
            select(territory_table.c.id).where(
                territory_table.c.id.in_(chain), territory_table.c.parent_id.is_(None)
            )
        ),
    )
    return any(get_rigour_territory(key) for key in await conn.scalars(stmt))


async def check_merged_survivor(conn: AsyncConnection, survivor: int) -> None:
    """Refuse a merge whose survivor breaks a rule of the hierarchy."""
    fault = await find_hierarchy_fault(conn, survivor)
    if fault is not None:
        raise Conflict(fault.message)


async def check_code_free(
    conn: AsyncConnection, code: str, territory_id: int | None
) -> None:
    stmt = select(territory_table.c.id).where(territory_table.c.code == code)
    holder = await conn.scalar(stmt)
    if holder is not None and holder != territory_id:
        msg = f"Code {code!r} belongs to territory {holder}"
        raise InvalidWrite(msg, loc=("body", "code"))


async def read_territories(
    conn: AsyncConnection, territories: list[Territory]
) -> list[TerritoryRead]:
    """Build read shapes for several territories with one query for their records."""
    records = await records_for(conn, RESOURCE, [t.id for t in territories])
    return [TerritoryRead.of(t, records[t.id]) for t in territories]


async def reconcile_territories(
    conn: AsyncConnection, query: ReconcileQuery
) -> tuple[list[TerritoryHit], int]:
    """Rank territories against the query; returns one page of hits and the total."""
    like = None
    if query.like is not None:
        like = str(await resolve_ref(conn, RESOURCE, query.like, ("body", "like")))
    scope = await expand_territories(conn, query.territory, query.territory_scope)
    rows, scores, total = await reconcile_rows(
        conn, territory_table, query, scope, like
    )
    reads = await read_territories(conn, [Territory(**row) for row in rows])
    hits = [TerritoryHit(**r.model_dump(), score=scores[str(r.id)]) for r in reads]
    return hits, total


async def read_territory(
    conn: AsyncConnection, territory: Territory
) -> TerritoryDetail:
    """Build the read shape of one territory, with its live facts."""
    read = (await read_territories(conn, [territory]))[0]
    facts = await facts_of(conn, RESOURCE, territory.id)
    return TerritoryDetail(**read.model_dump(), facts=facts)


async def delete_territory(conn: AsyncConnection, territory_id: int) -> None:
    """Delete a territory and its records, unless something still refers to it."""
    await delete_resource(conn, territory_table, territory_id)
    await bump_world(conn)


async def merge_territories(
    conn: AsyncConnection, refs: Sequence[RecordRef]
) -> Territory:
    """Merge the territories holding the records into one; returns the survivor."""
    survivor = await merge_by_refs(
        conn,
        territory_table,
        refs,
        check_before=check_merge,
        check_after=check_merged_survivor,
        never_filled=NULL_MEANS_ROOT,
    )
    await index_territory(conn, survivor)
    await bump_world(conn)
    return Territory(**await get_resource(conn, territory_table, survivor))


async def check_merge(conn: AsyncConnection, ids: Sequence[int]) -> None:
    """Refuse a merge with an ancestor, or one that would merge away rigour's own.

    Repointing the loser's children would put the survivor below itself.
    """
    for territory_id in ids:
        above = await territories_above(conn, territory_id) & set(ids)
        if above:
            msg = f"Territory {min(above)} is above territory {territory_id}"
            raise Conflict(msg)
    stmt = (
        select(record_table.c.resource_id)
        .where(
            record_table.c.resource == RESOURCE,
            record_table.c.namespace == NAMESPACE_RIGOUR,
            record_table.c.resource_id.in_(ids[1:]),
        )
        .limit(1)
    )
    rigour = await conn.scalar(stmt)
    if rigour is not None:
        msg = f"Territory {rigour} is one of rigour's and is never merged away"
        raise Conflict(msg)


async def territories_above(conn: AsyncConnection, territory_id: int) -> set[int]:
    """Return the ids of every territory above one in the hierarchy, in one query.

    The walk stops at a repeat, so a cycle in stored data still returns.
    """
    table = territory_table
    first = select(table.c.parent_id).where(
        table.c.id == territory_id, table.c.parent_id.is_not(None)
    )
    up = first.cte(recursive=True)
    step = select(table.c.parent_id).where(
        table.c.id == up.c.parent_id, table.c.parent_id.is_not(None)
    )
    up = up.union(step)
    return set((await conn.scalars(select(up.c.parent_id))).all())


async def territories_below(conn: AsyncConnection, territory_id: int) -> set[int]:
    """Return the ids of every territory below one in the hierarchy, in one query."""
    table = territory_table
    first = select(table.c.id).where(table.c.parent_id == territory_id)
    down = first.cte(recursive=True)
    step = select(table.c.id).where(table.c.parent_id == down.c.id)
    down = down.union(step)
    return set((await conn.scalars(select(down.c.id))).all())


async def expand_territories(
    conn: AsyncConnection, territory_ids: Sequence[int], scope: TerritoryScope
) -> set[int]:
    """Widen query territories along the hierarchy, as far as the scope says."""
    expanded = set(territory_ids)
    for territory_id in territory_ids:
        expanded |= await territories_below(conn, territory_id)
        if scope == TerritoryScope.chain:
            expanded |= await territories_above(conn, territory_id)
    return expanded


async def check_parent_not_below(
    conn: AsyncConnection, territory_id: int, parent_id: int
) -> None:
    """Raise `InvalidWrite` if the parent is the territory itself or below it."""
    if parent_id == territory_id or territory_id in await territories_above(
        conn, parent_id
    ):
        msg = f"Territory {parent_id} is the territory itself or below it"
        raise InvalidWrite(msg, loc=("body", "parent"))


async def touches_coded_territory(
    conn: AsyncConnection, namespace: str, key: str, data: TerritoryWrite
) -> bool:
    """Tell whether a territory write gives a code or lands on a territory that has one.

    For the write route's permission check, before the write: `Authz` lets a data
    editor write uncoded territories only. The records the write names, the key and
    every `same_as`, are resolved to their holders, since a `same_as` merges.
    """
    if data.code is not None:
        return True
    refs = [RecordRef(namespace=namespace, key=key), *data.same_as]
    ids = set((await resolve_records(conn, RESOURCE, refs)).values())
    if not ids:
        return False
    stmt = select(func.count()).where(
        territory_table.c.id.in_(ids), territory_table.c.code.is_not(None)
    )
    return bool(await conn.scalar(stmt))


async def territory_chain(conn: AsyncConnection, territory_id: int) -> list[Territory]:
    """Return a territory and its ancestors, nearest first.

    Walks cadre's own parents, since the finer units below rigour's set are unknown
    to rigour. A repeat ends the walk, so a cycle in stored data still returns.
    """
    chain: list[Territory] = []
    seen: set[int] = set()
    next_id: int | None = territory_id
    while next_id is not None and next_id not in seen:
        seen.add(next_id)
        territory = await get_territory(conn, next_id)
        chain.append(territory)
        next_id = territory.parent_id
    return chain


def territory_facts(chain: Sequence[Territory]) -> list[dict[str, Any]]:
    """Derive the FtM `country` and `subnationalArea` rows of a territory chain.

    The country is the nearest territory whose code rigour marks as an FtM country
    value; every territory below it gives a `subnationalArea` with its label, nearest
    first, so a position in Munich reads `de` and Munich, Bavaria. A chain with no
    such territory gives areas only. Each row names its territory in
    `original_value` as `territory:<id>`.
    """
    rows: list[dict[str, Any]] = []
    for territory in chain:
        rigour = (
            None if territory.code is None else get_rigour_territory(territory.code)
        )
        if rigour is not None and rigour.is_ftm:
            rows.append(derived_row("country", rigour.code, territory))
            break
        rows.append(derived_row("subnationalArea", territory.label, territory))
    return rows


def derived_row(prop: str, value: str, territory: Territory) -> dict[str, Any]:
    return {
        "property": prop,
        "value": value,
        "original_value": f"territory:{territory.id}",
        "lang": None,
        "source_url": None,
        "origin": None,
        "rank": Rank.derived.value,
    }
