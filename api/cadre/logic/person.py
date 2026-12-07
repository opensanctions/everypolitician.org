"""Persons: reading, writing, merging and deleting them by record key."""

from collections import defaultdict
from collections.abc import Mapping, Sequence
from typing import Any, NamedTuple

from rigour.langs import LangStr
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncConnection

from cadre.exc import InvalidWrite
from cadre.logic import dates
from cadre.logic.fact import facts_of, record_join, save_with_facts
from cadre.logic.merge import merge_by_refs, resolve_target
from cadre.logic.reconcile import index_person, reconcile_rows
from cadre.logic.record import (
    delete_resource,
    get_resource,
    get_resource_by_key,
    page_resources,
    records_for,
    resolve_ref,
)
from cadre.logic.territory import expand_territories
from cadre.logic.text import pick_label
from cadre.model import (
    Account,
    Person,
    Rank,
    fact_table,
    person_table,
    record_table,
)
from cadre.shapes.common import RecordRef
from cadre.shapes.person import PersonDetail, PersonHit, PersonRead, PersonWrite
from cadre.shapes.reconcile import ReconcileQuery

RESOURCE = person_table.name


async def get_person(conn: AsyncConnection, person_id: int) -> Person:
    return Person(**await get_resource(conn, person_table, person_id))


async def get_person_by_key(conn: AsyncConnection, namespace: str, key: str) -> Person:
    return Person(**await get_resource_by_key(conn, person_table, namespace, key))


async def list_persons(
    conn: AsyncConnection, limit: int, offset: int
) -> tuple[list[Person], int]:
    rows, total = await page_resources(conn, person_table, [], limit, offset)
    return [Person(**row) for row in rows], total


async def write_person(
    conn: AsyncConnection,
    namespace: str,
    key: str,
    data: PersonWrite,
    account: Account | None = None,
) -> tuple[Person, bool]:
    """Create or update the person holding a record; returns it and whether created."""
    existing_id = await resolve_target(conn, person_table, namespace, key, data.same_as)
    columns = data.given(creating=existing_id is None)
    row, created = await save_with_facts(
        conn,
        person_table,
        existing_id,
        columns,
        namespace,
        key,
        data.same_as,
        data.facts,
        account,
        pick=pick_person_columns,
    )
    await index_person(conn, row["id"])
    return Person(**row), created


def pick_person_columns(
    facts: Mapping[str, Sequence[LangStr]], columns: Mapping[str, Any]
) -> dict[str, Any]:
    """Pick a person's label from its names when it has none.

    A label a write or a job set stays; a person with neither a label nor a name or
    alias to pick one from is refused.
    """
    if columns.get("label") is not None:
        return {}
    label = pick_label(facts.get("name", []), facts.get("alias", []))
    if label is None:
        msg = "A person needs a label, or a name or alias fact to pick one from"
        raise InvalidWrite(msg, loc=("body", "label"))
    return {"label": label}


class LifeDates(NamedTuple):
    birth: str | None
    death: str | None


async def birth_and_death_dates(
    conn: AsyncConnection, person_ids: Sequence[int]
) -> dict[int, LifeDates]:
    """Return the birth and death dates of persons, picked from their facts.

    For logic that turns on a person's age or death, such as a tenure's status. Each
    date is the earliest of the most precise values, so of two death dates the one
    that ends a tenure sooner wins. Every id asked for is in the result.
    """
    stmt = (
        select(record_table.c.resource_id, fact_table.c.property, fact_table.c.value)
        .join(record_table, record_join())
        .where(
            record_table.c.resource == RESOURCE,
            record_table.c.resource_id.in_(person_ids),
            fact_table.c.property.in_(["birthDate", "deathDate"]),
            fact_table.c.rank != Rank.deprecated.value,
            fact_table.c.deleted_at.is_(None),
        )
    )
    values: dict[tuple[int, str], list[str]] = defaultdict(list)
    for row in await conn.execute(stmt):
        values[(row.resource_id, row.property)].append(row.value)
    return {
        person_id: LifeDates(
            birth=dates.earliest(values[(person_id, "birthDate")]),
            death=dates.earliest(values[(person_id, "deathDate")]),
        )
        for person_id in person_ids
    }


async def delete_person(conn: AsyncConnection, person_id: int) -> None:
    """Delete a person and their records, unless something still refers to them."""
    await delete_resource(conn, person_table, person_id)


async def merge_persons(conn: AsyncConnection, refs: Sequence[RecordRef]) -> Person:
    """Merge the persons holding the records into one; returns the survivor."""
    survivor = await merge_by_refs(conn, person_table, refs)
    await index_person(conn, survivor)
    return Person(**await get_resource(conn, person_table, survivor))


async def read_persons(
    conn: AsyncConnection, persons: list[Person]
) -> list[PersonRead]:
    """Build read shapes for several persons with one query for their records."""
    records = await records_for(conn, RESOURCE, [p.id for p in persons])
    return [PersonRead.of(p, records[p.id]) for p in persons]


async def reconcile_persons(
    conn: AsyncConnection, query: ReconcileQuery
) -> tuple[list[PersonHit], int]:
    """Rank persons against the query; returns one page of hits and the total."""
    like = None
    if query.like is not None:
        like = str(await resolve_ref(conn, RESOURCE, query.like, ("body", "like")))
    scope = await expand_territories(conn, query.territory, query.territory_scope)
    rows, scores, total = await reconcile_rows(conn, person_table, query, scope, like)
    reads = await read_persons(conn, [Person(**row) for row in rows])
    return [PersonHit(**r.model_dump(), score=scores[str(r.id)]) for r in reads], total


async def read_person(conn: AsyncConnection, person: Person) -> PersonDetail:
    """Build the read shape of one person, with its live facts."""
    read = (await read_persons(conn, [person]))[0]
    facts = await facts_of(conn, RESOURCE, person.id)
    return PersonDetail(**read.model_dump(), facts=facts)
