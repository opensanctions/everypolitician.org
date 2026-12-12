"""Persons: reading, writing, merging and deleting them by record key."""

from collections.abc import Mapping, Sequence
from typing import Any

from rigour.langs import LangStr
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncConnection

from cadre.exc import Conflict, InvalidWrite
from cadre.logic import dates
from cadre.logic.fact import facts_of, repick, save_with_facts
from cadre.logic.merge import merge_by_refs, resolve_target
from cadre.logic.operation import Operation
from cadre.logic.reconcile import index_person, reconcile_rows
from cadre.logic.record import (
    delete_resource,
    get_resource,
    get_resource_by_key,
    page_resources,
    records_for,
    resolve_ref,
)
from cadre.logic.tenure import live_tenure_ids_of_person, repick_tenures
from cadre.logic.territory import expand_territories
from cadre.logic.text import pick_label
from cadre.model import (
    DECIDED,
    REMOVED,
    Person,
    PersonStatus,
    person_table,
)
from cadre.shapes.common import RecordRef
from cadre.shapes.person import PersonDetail, PersonHit, PersonRead, PersonWrite
from cadre.shapes.reconcile import ReconcileQuery

RESOURCE = person_table.name
# How many persons the repick sweep reads at once.
SWEEP_BATCH = 1000


async def get_person(conn: AsyncConnection, person_id: int) -> Person:
    return Person(**await get_resource(conn, person_table, person_id))


async def get_person_by_key(conn: AsyncConnection, namespace: str, key: str) -> Person:
    return Person(**await get_resource_by_key(conn, person_table, namespace, key))


async def list_persons(
    conn: AsyncConnection, limit: int, offset: int, withhold_restricted: bool = False
) -> tuple[list[Person], int]:
    """List persons, leaving out restricted ones when the caller may not see them."""
    conditions = []
    if withhold_restricted:
        conditions.append(person_table.c.status != PersonStatus.restricted.value)
    rows, total = await page_resources(conn, person_table, conditions, limit, offset)
    return [Person(**row) for row in rows], total


async def write_person(
    conn: AsyncConnection,
    namespace: str,
    key: str,
    data: PersonWrite,
    op: Operation,
) -> tuple[Person, bool]:
    """Create or update the person holding a record; returns it and whether created.

    A death date the write changes, or a `same_as` merge brings, is carried into the
    person's tenures, whose `ended_on` and status follow it. A suppressed person
    takes no writes.
    """
    existing_id, merged = await resolve_target(
        conn,
        person_table,
        namespace,
        key,
        data.same_as,
        op,
        check_before=check_undecided,
    )
    stored = None if existing_id is None else await get_person(conn, existing_id)
    if stored is not None and stored.status == PersonStatus.suppressed:
        msg = f"Person {stored.id} is suppressed and takes no writes"
        raise InvalidWrite(msg, loc=("path",))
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
        op,
        pick=pick_person_columns,
    )
    person = Person(**row)
    # A merge fills the survivor's death from a loser before `stored` is read, so
    # the dates agree while the loser's tenures are still picked against its life.
    if merged or stored is None or stored.death_date != person.death_date:
        await repick_tenures(conn, await live_tenure_ids_of_person(conn, person.id))
    await index_person(conn, person.id)
    return person, created


def pick_person_columns(
    facts: Mapping[str, Sequence[LangStr]], columns: Mapping[str, Any]
) -> dict[str, Any]:
    """Pick a person's life dates from its facts, and its label when it has none.

    Each date is the earliest of the most precise values, so of two death dates the
    one that ends a tenure sooner wins. A label a write or a job set stays; a create
    with neither a label nor a name or alias to pick one from is refused. A slimmed
    person keeps their life dates where no fact gives one, while they
    are removed or still without a label, since exposure reads them.
    """
    existing = "id" in columns
    slimmed = existing and (
        columns.get("status") in REMOVED or columns.get("label") is None
    )
    picked: dict[str, Any] = {}
    for column, prop in (("birth_date", "birthDate"), ("death_date", "deathDate")):
        value = dates.earliest(facts.get(prop, []))
        stored = columns.get(column)
        if value is None and slimmed and stored is not None:
            value = stored
        picked[column] = value
    if columns.get("label") is None:
        label = pick_label(facts.get("name", []), facts.get("alias", []))
        if label is None and not existing:
            msg = "A person needs a label, or a name or alias fact to pick one from"
            raise InvalidWrite(msg, loc=("body", "label"))
        picked["label"] = label
    return picked


async def repick_persons(conn: AsyncConnection) -> None:
    """Recompute the picked columns of every live person.

    For `cadre reprocess`: a column added after the facts were written is only
    filled here. The tenures of a person whose death date moves are not repicked
    here; the tenure sweep that follows reads the columns.
    """
    after = 0
    while True:
        stmt = (
            select(person_table.c.id)
            .where(person_table.c.id > after, person_table.c.merged_into_id.is_(None))
            .order_by(person_table.c.id)
            .limit(SWEEP_BATCH)
        )
        ids = list((await conn.scalars(stmt)).all())
        if not ids:
            return
        await repick(conn, person_table, ids, pick_person_columns)
        after = ids[-1]


async def delete_person(conn: AsyncConnection, person_id: int, op: Operation) -> None:
    """Delete a person and their records, unless something still refers to them.

    A restricted or suppressed person is refused: deleting frees their records, so
    the next import would recreate them as if nothing had been decided.
    """
    decided = await decided_person(conn, [person_id])
    if decided is not None:
        msg = f"Person {person_id} is {decided[1]} and is not deleted"
        raise InvalidWrite(msg, loc=("path",))
    await delete_resource(conn, person_table, person_id, op)


async def decided_person(
    conn: AsyncConnection, ids: Sequence[int]
) -> tuple[int, str] | None:
    """Return the first of the persons that is restricted or suppressed, and its status.

    A human has decided about such a person's data, so changes that would erase it or
    move it between persons wait until the decision is lifted.
    """
    stmt = (
        select(person_table.c.id, person_table.c.status)
        .where(
            person_table.c.id.in_(ids),
            person_table.c.status.in_([s.value for s in DECIDED]),
        )
        .order_by(person_table.c.id)
        .limit(1)
    )
    row = (await conn.execute(stmt)).first()
    return None if row is None else (row.id, row.status)


async def check_undecided(conn: AsyncConnection, ids: Sequence[int]) -> None:
    """Refuse a merge that involves a restricted or suppressed person."""
    decided = await decided_person(conn, ids)
    if decided is not None:
        raise Conflict(f"Person {decided[0]} is {decided[1]} and is not merged")


async def merge_persons(
    conn: AsyncConnection, refs: Sequence[RecordRef], op: Operation
) -> Person:
    """Merge the persons holding the records into one; returns the survivor.

    The survivor's columns are repicked from the facts the losers brought, and its
    tenures follow a death date that moved.
    """
    survivor = await merge_by_refs(
        conn, person_table, refs, op, check_before=check_undecided
    )
    await refresh_person(conn, survivor)
    return Person(**await get_resource(conn, person_table, survivor))


async def refresh_person(conn: AsyncConnection, person_id: int) -> None:
    """Repick and reindex a person whose facts changed outside a write.

    For a merge, which brings the losers' facts, and for retiring facts. The live
    tenures are repicked too, since the death date may have moved.
    """
    await repick(conn, person_table, [person_id], pick_person_columns)
    await repick_tenures(conn, await live_tenure_ids_of_person(conn, person_id))
    await index_person(conn, person_id)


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
