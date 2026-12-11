"""Removal: the states in which cadre stops processing a person's data.

`active` and `lapsed` follow the person's exposure and are kept current by the sweep
in `cadre reprocess`; `restricted` and `suppressed` are decided by a human and outrank
them. Slimming deletes a removed person's facts and label and coarsens their life dates
to years, keeping their records and tenures: a job writing by a known key reaches the
same person, and a new office still makes them exposed.
"""

from datetime import date

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncConnection

from cadre import settings
from cadre.authz import Action, Authz, Resource
from cadre.exc import InvalidWrite
from cadre.logic.coded import drop_index_row
from cadre.logic.exposure import (
    ONE_DAY,
    person_exposure,
    person_retention,
    system_cutoff,
)
from cadre.logic.fact import purge_facts, record_join
from cadre.logic.operation import Operation
from cadre.logic.person import get_person
from cadre.logic.reconcile import index_person
from cadre.logic.record import update_resource
from cadre.logic.tenure import live_tenure_ids_of_person, repick_tenures
from cadre.model import (
    DECIDED,
    Person,
    PersonStatus,
    fact_table,
    person_table,
    record_table,
)
from cadre.shapes.exposure import Discard, PersonExposure

# How many persons the status sweep reads at once.
SWEEP_BATCH = 1000


def lapse_start(person: Person, exposure: PersonExposure) -> date | None:
    """Return the first day nothing retains the person; None while something does.

    A person never retained, or discarded as a minor, lapses from their creation.
    """
    if exposure.retained:
        return None
    if exposure.discarded == Discard.minor:
        return person.created_at.date()
    retentions = [t.retention for t in exposure.tenures if t.retention is not None]
    cutoff = system_cutoff(person.birth_date, person.death_date)
    _, last = person_retention(retentions, cutoff, exposure.as_of)
    if last is None:
        return person.created_at.date()
    return last + ONE_DAY


async def computed_status(
    conn: AsyncConnection, person: Person, as_of: date
) -> tuple[PersonStatus, date | None]:
    """Return the status a person's exposure gives on a day, and when they lapsed."""
    start = lapse_start(person, await person_exposure(conn, person, as_of))
    status = PersonStatus.active if start is None else PersonStatus.lapsed
    return status, start


def year_of(value: str | None) -> str | None:
    return None if value is None else value[:4]


async def has_facts(conn: AsyncConnection, person_id: int) -> bool:
    """Tell whether any fact row, retired ones included, sits on the person's records."""
    stmt = (
        select(fact_table.c.id)
        .join(record_table, record_join())
        .where(
            record_table.c.resource == person_table.name,
            record_table.c.resource_id == person_id,
        )
        .limit(1)
    )
    return (await conn.execute(stmt)).first() is not None


async def slim_person(conn: AsyncConnection, person: Person) -> None:
    """Delete a person's facts and label, and keep only the years of their life dates.

    The years keep the system rules and the tenures' ends working; the tenures follow
    a death date that moved. A year reads as its last day, so the cutoff and tenure
    ends can move up to a year later: a person slimmed within a year of lapsing may
    read as active until that year runs out, with none of their data back.
    """
    await purge_facts(conn, person_table.name, person.id)
    death = year_of(person.death_date)
    values = {
        "label": None,
        "birth_date": year_of(person.birth_date),
        "death_date": death,
        "changed_at": func.now(),
    }
    await update_resource(conn, person_table, person.id, values)
    await drop_index_row(conn, person_table.name, str(person.id))
    if death != person.death_date:
        await repick_tenures(conn, await live_tenure_ids_of_person(conn, person.id))


async def set_status(
    conn: AsyncConnection, person: Person, status: PersonStatus
) -> Person:
    if person.status == status:
        return person
    values = {"status": status.value, "changed_at": func.now()}
    return Person(**await update_resource(conn, person_table, person.id, values))


async def refresh_person_statuses(
    conn: AsyncConnection, as_of: date
) -> tuple[int, int]:
    """Set every undecided person's computed status, and slim the long lapsed.

    For `cadre reprocess`: lapse moves with the clock and with policy, without a
    write to the person. A person is slimmed once they have been lapsed for
    `LAPSE_GRACE`, and again on every run that finds facts a job sent since.
    Returns how many statuses changed and how many persons were slimmed.
    """
    changed = slimmed = 0
    after = 0
    while True:
        stmt = (
            select(person_table)
            .where(
                person_table.c.id > after,
                person_table.c.merged_into_id.is_(None),
                person_table.c.status.not_in([s.value for s in DECIDED]),
            )
            .order_by(person_table.c.id)
            .limit(SWEEP_BATCH)
        )
        persons = [Person(**row._mapping) for row in await conn.execute(stmt)]
        if not persons:
            return changed, slimmed
        for person in persons:
            status, start = await computed_status(conn, person, as_of)
            if status != person.status:
                person = await set_status(conn, person, status)
                changed += 1
            if start is None or start + settings.LAPSE_GRACE > as_of:
                continue
            if person.label is not None or await has_facts(conn, person.id):
                await slim_person(conn, person)
                slimmed += 1
        after = persons[-1].id


def withheld(authz: Authz, person: Person) -> bool:
    """Tell whether a caller sees only a person's id, status and records.

    A restricted person's data is kept but not used, so it is shown only to callers
    who may decide about it.
    """
    return person.status == PersonStatus.restricted and not authz.can(
        Resource.person, Action.remove
    )


def require_visible(authz: Authz, person: Person) -> None:
    """Refuse a read that would show a restricted person's data to a caller who may
    not decide about it."""
    if person.status == PersonStatus.restricted:
        authz.require(Resource.person, Action.remove)


def redact(person: Person) -> Person:
    """Return the person with their label and life dates left out."""
    return person.model_copy(
        update={"label": None, "birth_date": None, "death_date": None}
    )


async def restrict_person(
    conn: AsyncConnection, person_id: int, op: Operation
) -> Person:
    """Keep a person's data but stop using it while a dispute is open.

    The person leaves the reconcile index until the restriction is lifted.
    """
    person = await get_person(conn, person_id)
    if person.status != PersonStatus.restricted:
        op.touch(person_table.name, person_id)
    restricted = await set_status(conn, person, PersonStatus.restricted)
    await drop_index_row(conn, person_table.name, str(person_id))
    return restricted


async def suppress_person(
    conn: AsyncConnection, person_id: int, op: Operation
) -> Person:
    """Stop processing a person's data after a successful objection or erasure.

    The person is slimmed at once and takes no writes until the decision is lifted.
    """
    person = await get_person(conn, person_id)
    if person.status != PersonStatus.suppressed:
        op.touch(person_table.name, person_id)
    await slim_person(conn, person)
    return await set_status(
        conn, await get_person(conn, person_id), PersonStatus.suppressed
    )


async def release_person(
    conn: AsyncConnection, person_id: int, as_of: date, op: Operation
) -> Person:
    """Lift a restriction or suppression; the person takes the status exposure gives."""
    person = await get_person(conn, person_id)
    if person.status not in DECIDED:
        msg = f"Person {person.id} is {person.status}, not restricted or suppressed"
        raise InvalidWrite(msg, loc=("path",))
    op.touch(person_table.name, person_id)
    status, _ = await computed_status(conn, person, as_of)
    released = await set_status(conn, person, status)
    await index_person(conn, person_id)
    return released
