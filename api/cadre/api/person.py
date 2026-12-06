from fastapi import APIRouter, Response, status

from cadre.api.params import LimitQuery, OffsetQuery
from cadre.db import ConnDep
from cadre.logic import person as logic
from cadre.shapes.common import Page
from cadre.shapes.person import PersonRead, PersonWrite

router = APIRouter(prefix="/persons", tags=["Persons"])


@router.get("", summary="List persons")
async def list_persons(
    conn: ConnDep, limit: LimitQuery = 100, offset: OffsetQuery = 0
) -> Page[PersonRead]:
    rows, total = await logic.list_persons(conn, limit, offset)
    results = await logic.read_persons(conn, rows)
    return Page(results=results, total=total, limit=limit, offset=offset)


@router.get("/{person_id}", summary="Get a person by id")
async def get_person(conn: ConnDep, person_id: int) -> PersonRead:
    person = await logic.get_person(conn, person_id)
    return await logic.read_person(conn, person)


@router.get("/r/{namespace}/{key}", summary="Get a person by record key")
async def get_person_by_key(conn: ConnDep, namespace: str, key: str) -> PersonRead:
    person = await logic.get_person_by_key(conn, namespace, key)
    return await logic.read_person(conn, person)


@router.patch(
    "/r/{namespace}/{key}",
    summary="Create or update a person by record key",
    responses={status.HTTP_201_CREATED: {"model": PersonRead}},
)
async def write_person(
    conn: ConnDep, namespace: str, key: str, data: PersonWrite, response: Response
) -> PersonRead:
    person, created = await logic.write_person(conn, namespace, key, data)
    await conn.commit()
    if created:
        response.status_code = status.HTTP_201_CREATED
    return await logic.read_person(conn, person)


@router.delete(
    "/{person_id}",
    summary="Delete a person by id",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_person(conn: ConnDep, person_id: int) -> None:
    await logic.delete_person(conn, person_id)
    await conn.commit()


@router.delete(
    "/r/{namespace}/{key}",
    summary="Delete a person by record key",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_person_by_key(conn: ConnDep, namespace: str, key: str) -> None:
    person = await logic.get_person_by_key(conn, namespace, key)
    await logic.delete_person(conn, person.id)
    await conn.commit()
