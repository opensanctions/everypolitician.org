"""Trees over `parent_id`: the territory and body hierarchies.

A resource may not sit below itself, and a merge may not join a resource with one of
its ancestors; both would turn the tree into a cycle.
"""

from collections.abc import Sequence

from sqlalchemy import Table, select
from sqlalchemy.ext.asyncio import AsyncConnection

from cadre.exc import Conflict, InvalidWrite
from cadre.logic.coded import noun


async def ancestors(conn: AsyncConnection, table: Table, resource_id: int) -> set[int]:
    """Return the ids above a resource in its `parent_id` hierarchy, in one query.

    For the territory and body trees. The walk stops at a repeat, so even a cycle in
    stored data returns.
    """
    start = select(table.c.parent_id).where(table.c.id == resource_id)
    up = start.where(table.c.parent_id.is_not(None)).cte(recursive=True)
    step = select(table.c.parent_id).where(
        table.c.id == up.c.parent_id, table.c.parent_id.is_not(None)
    )
    up = up.union(step)
    return set((await conn.scalars(select(up.c.parent_id))).all())


async def check_parent(
    conn: AsyncConnection, table: Table, resource_id: int, parent_id: int
) -> None:
    """Raise `InvalidWrite` if the parent is the resource itself or below it.

    Either would make the resource its own ancestor.
    """
    if parent_id == resource_id or resource_id in await ancestors(
        conn, table, parent_id
    ):
        msg = f"A {noun(table)} cannot be its own ancestor"
        raise InvalidWrite(msg, loc=("body", "parent"))


async def check_no_ancestors(
    conn: AsyncConnection, table: Table, ids: Sequence[int]
) -> None:
    """Refuse with `Conflict` to merge a resource with one of its ancestors.

    Repointing the loser's children would make the survivor its own ancestor.
    """
    for start in ids:
        above = await ancestors(conn, table, start) & set(ids)
        if above:
            what = noun(table)
            parent = min(above)
            msg = f"{what.capitalize()} {parent} is an ancestor of {what} {start}"
            raise Conflict(msg)
