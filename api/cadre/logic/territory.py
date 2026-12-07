"""Territories: reading, writing and merging them by record key."""

from collections.abc import Sequence

from rigour.territories import get_territory as get_rigour_territory
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncConnection

from cadre.exc import Conflict, InvalidWrite
from cadre.keys import NAMESPACE_RIGOUR
from cadre.logic.fact import facts_of, save_with_facts
from cadre.logic.hierarchy import ancestors, check_no_ancestors, check_parent
from cadre.logic.merge import merge_by_refs, resolve_target
from cadre.logic.record import (
    delete_resource,
    get_resource,
    get_resource_by_key,
    page_resources,
    records_for,
    resolve_refs,
)
from cadre.model import Account, Territory, record_table, territory_table
from cadre.shapes.common import RecordRef
from cadre.shapes.territory import TerritoryDetail, TerritoryRead, TerritoryWrite

RESOURCE = territory_table.name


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
    existing_id = await resolve_target(
        conn, territory_table, namespace, key, data.same_as, check_merge
    )
    columns = data.given(creating=existing_id is None)
    await resolve_refs(conn, columns, {"parent": (RESOURCE, "parent_id")})
    if existing_id is not None and columns.get("parent_id") is not None:
        await check_parent(conn, territory_table, existing_id, columns["parent_id"])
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
    await check_rooted(conn, row["id"])
    return Territory(**row), created


async def check_rooted(conn: AsyncConnection, territory_id: int) -> None:
    """Raise `InvalidWrite` unless the territory's parent chain ends in rigour's.

    The root must hold a rigour record that rigour itself knows. Run after a write,
    which is the only way to break the rule: a rigour territory is never merged away,
    so a root keeps its rigour records, and a territory with children is not deleted.
    """
    chain = {territory_id} | await ancestors(conn, territory_table, territory_id)
    stmt = select(record_table.c.resource_id, record_table.c.key).where(
        record_table.c.resource == RESOURCE,
        record_table.c.namespace == NAMESPACE_RIGOUR,
        record_table.c.resource_id.in_(
            select(territory_table.c.id).where(
                territory_table.c.id.in_(chain), territory_table.c.parent_id.is_(None)
            )
        ),
    )
    if any(get_rigour_territory(key) for _, key in await conn.execute(stmt)):
        return
    msg = f"Territory {territory_id} has no rigour territory at the top of its chain"
    raise InvalidWrite(msg, loc=("body", "parent"))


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


async def merge_territories(
    conn: AsyncConnection, refs: Sequence[RecordRef]
) -> Territory:
    """Merge the territories holding the records into one; returns the survivor."""
    survivor = await merge_by_refs(conn, territory_table, refs, check_merge)
    return Territory(**await get_resource(conn, territory_table, survivor))


async def check_merge(conn: AsyncConnection, ids: Sequence[int]) -> None:
    """Refuse a merge with an ancestor, or one that would merge away rigour's own."""
    await check_no_ancestors(conn, territory_table, ids)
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
