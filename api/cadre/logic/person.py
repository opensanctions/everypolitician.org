"""Persons: reading, writing and deleting them by record key."""

from sqlalchemy.ext.asyncio import AsyncConnection

from cadre.logic.record import (
    delete_resource,
    find_target,
    get_resource,
    get_resource_by_key,
    page_resources,
    records_for,
    save_resource,
)
from cadre.model import Person, person_table
from cadre.shapes.person import PersonRead, PersonWrite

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
    conn: AsyncConnection, namespace: str, key: str, data: PersonWrite
) -> tuple[Person, bool]:
    """Create or update the person holding a record; returns it and whether created."""
    existing_id = await find_target(conn, person_table, namespace, key, data.same_as)
    columns = data.given(creating=existing_id is None)
    row, created = await save_resource(
        conn, person_table, existing_id, columns, namespace, key, data.same_as
    )
    return Person(**row), created


async def delete_person(conn: AsyncConnection, person_id: int) -> None:
    """Delete a person and their records, unless something still refers to them."""
    await delete_resource(conn, person_table, person_id)


async def read_persons(
    conn: AsyncConnection, persons: list[Person]
) -> list[PersonRead]:
    """Build read shapes for several persons with one query for their records."""
    records = await records_for(conn, RESOURCE, [p.id for p in persons])
    return [PersonRead.of(p, records[p.id]) for p in persons]


async def read_person(conn: AsyncConnection, person: Person) -> PersonRead:
    return (await read_persons(conn, [person]))[0]
