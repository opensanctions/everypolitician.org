"""Retiring facts, and recomputing the columns picked from them.

Above the resource modules, so that it calls each resource's picking function by name;
`cadre.logic.fact` retires the rows.
"""

from collections.abc import Sequence
from functools import partial

from sqlalchemy import Table
from sqlalchemy.ext.asyncio import AsyncConnection

from cadre.exc import InvalidWrite
from cadre.logic import fact
from cadre.logic.body import pick_body_columns
from cadre.logic.operation import Operation
from cadre.logic.person import decided_person, pick_person_columns
from cadre.logic.position import in_historical_territory, pick_position_columns
from cadre.logic.reconcile import (
    index_body,
    index_person,
    index_position,
    index_territory,
)
from cadre.logic.tenure import live_tenure_ids_of_person, repick_tenures
from cadre.logic.territory import pick_territory_columns
from cadre.model import (
    body_table,
    person_table,
    position_table,
    tenure_table,
    territory_table,
)


async def retire_facts(
    conn: AsyncConnection, op: Operation, ids: Sequence[int], batch: bool = True
) -> None:
    """Retire facts by id, as `fact.retire_fact_rows` does, and repick their resources.

    Refused when any fact is a restricted or suppressed person's; the caller's
    transaction then rolls the retirement back.
    """
    changed = await fact.retire_fact_rows(conn, op.authz, ids, batch)
    await refuse_decided(conn, changed.get(person_table.name, set()))
    await repick_changed(conn, changed, op)


async def retire_record_facts(
    conn: AsyncConnection, table: Table, namespace: str, key: str, op: Operation
) -> None:
    """Retire the live facts of one record and repick its resource.

    Refused for a restricted or suppressed person, as `retire_facts` is.
    """
    resource_id = await fact.retire_record_fact_rows(conn, table, namespace, key)
    if resource_id is None:
        return
    if table is person_table:
        await refuse_decided(conn, {resource_id})
    await repick_changed(conn, {table.name: {resource_id}}, op)


async def refuse_decided(conn: AsyncConnection, person_ids: set[int]) -> None:
    """Refuse retiring the facts of a person whose data a human has decided about."""
    if not person_ids:
        return
    decided = await decided_person(conn, sorted(person_ids))
    if decided is not None:
        msg = f"Person {decided[0]} is {decided[1]} and keeps their facts"
        raise InvalidWrite(msg, loc=("path",))


async def repick_changed(
    conn: AsyncConnection, changed: dict[str, set[int]], op: Operation
) -> None:
    """Touch, repick and reindex the resources whose facts were retired.

    Every resource is reindexed, not only those whose picked column moved: a retired
    alias changes what the index holds without changing the label. A person's
    tenures are repicked too, since a retired death date changes their `ended_on`.
    """
    for resource, resource_ids in sorted(changed.items()):
        for resource_id in sorted(resource_ids):
            op.touch(resource, resource_id)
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
    territories = sorted(changed.get(territory_table.name, set()))
    await fact.repick(conn, territory_table, territories, pick_territory_columns)
    for territory_id in territories:
        await index_territory(conn, territory_id)
    tenures = sorted(changed.get(tenure_table.name, set()))
    await repick_tenures(conn, tenures)
