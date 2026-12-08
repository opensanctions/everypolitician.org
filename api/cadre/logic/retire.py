"""Retiring facts, and recomputing the columns picked from them.

Above the resource modules, so that it calls each resource's picking function by name;
`cadre.logic.fact` retires the rows.
"""

from collections.abc import Sequence
from functools import partial

from sqlalchemy import Table
from sqlalchemy.ext.asyncio import AsyncConnection

from cadre.authz import Authz
from cadre.logic import fact
from cadre.logic.body import pick_body_columns
from cadre.logic.person import pick_person_columns
from cadre.logic.position import in_historical_territory, pick_position_columns
from cadre.logic.reconcile import (
    index_body,
    index_person,
    index_position,
    index_territory,
)
from cadre.logic.tenure import live_tenure_ids_of_person, repick_tenures
from cadre.model import (
    body_table,
    person_table,
    position_table,
    tenure_table,
    territory_table,
)


async def retire_facts(
    conn: AsyncConnection, authz: Authz, ids: Sequence[int], batch: bool = True
) -> None:
    """Retire facts by id, as `fact.retire_fact_rows` does, and repick their resources."""
    changed = await fact.retire_fact_rows(conn, authz, ids, batch)
    await repick_changed(conn, changed)


async def retire_record_facts(
    conn: AsyncConnection, table: Table, namespace: str, key: str
) -> None:
    """Retire the live facts of one record and repick its resource."""
    resource_id = await fact.retire_record_fact_rows(conn, table, namespace, key)
    if resource_id is not None:
        await repick_changed(conn, {table.name: {resource_id}})


async def repick_changed(conn: AsyncConnection, changed: dict[str, set[int]]) -> None:
    """Repick and reindex the resources whose facts were retired.

    Every resource is reindexed, not only those whose picked column moved: a retired
    alias changes what the index holds without changing the label. A person's
    tenures are repicked too, since a retired death date changes their `ended_on`.
    """
    bodies = sorted(changed.get(body_table.name, set()))
    await fact.repick(conn, body_table, bodies, pick_body_columns)
    for body_id in bodies:
        await index_body(conn, body_id)
    for position_id in sorted(changed.get(position_table.name, set())):
        historical = await in_historical_territory(conn, position_id)
        pick = partial(pick_position_columns, historical=historical)
        await fact.repick(conn, position_table, [position_id], pick)
        await index_position(conn, position_id)
    persons = sorted(changed.get(person_table.name, set()))
    await fact.repick(conn, person_table, persons, pick_person_columns)
    for person_id in persons:
        await repick_tenures(conn, await live_tenure_ids_of_person(conn, person_id))
        await index_person(conn, person_id)
    for territory_id in sorted(changed.get(territory_table.name, set())):
        await index_territory(conn, territory_id)
    tenures = sorted(changed.get(tenure_table.name, set()))
    await repick_tenures(conn, tenures)
