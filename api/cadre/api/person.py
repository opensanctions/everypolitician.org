from typing import Annotated

from fastapi import APIRouter, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncConnection

from cadre.api.audit import add_history_route
from cadre.api.fact import add_fact_routes
from cadre.api.params import (
    MERGE_DESCRIPTION,
    NOTE,
    AsOfQuery,
    LimitQuery,
    OffsetQuery,
    OperationDep,
)
from cadre.authz import Action, Authz, AuthzDep, Resource, requires
from cadre.db import ConnDep
from cadre.logic import exposure, removal
from cadre.logic import person as logic
from cadre.logic.operation import commit
from cadre.model import Person, person_table
from cadre.shapes.common import MergeWrite, Page
from cadre.shapes.exposure import PersonExposure
from cadre.shapes.person import PersonDetail, PersonHit, PersonRead, PersonWrite
from cadre.shapes.reconcile import ReconcileQuery

PERSON_READ = requires(Resource.person, Action.read)
PERSON_WRITE = requires(Resource.person, Action.write)
PERSON_REMOVE = requires(Resource.person, Action.remove)

router = APIRouter(prefix="/persons", tags=["Persons"])


async def answer(conn: AsyncConnection, authz: Authz, person: Person) -> PersonDetail:
    """Build the person read a caller may see: only id, status and records of a
    restricted person for a caller who may not decide about them."""
    if not removal.withheld(authz, person):
        return await logic.read_person(conn, person)
    read = (await logic.read_persons(conn, [removal.redact(person)]))[0]
    return PersonDetail(**read.model_dump(), facts={})


@router.get("", summary="List persons", dependencies=[PERSON_READ])
async def list_persons(
    conn: ConnDep, authz: AuthzDep, limit: LimitQuery = 100, offset: OffsetQuery = 0
) -> Page[PersonRead]:
    """Restricted persons are listed only to callers who may decide about them."""
    withhold = not authz.can(Resource.person, Action.remove)
    rows, total = await logic.list_persons(conn, limit, offset, withhold)
    results = await logic.read_persons(conn, rows)
    return Page(results=results, total=total, limit=limit, offset=offset)


@router.post(
    "/_merge",
    summary="Merge persons into one",
    description=MERGE_DESCRIPTION,
    dependencies=[PERSON_WRITE],
)
async def merge_persons(
    conn: ConnDep, op: OperationDep, data: MergeWrite
) -> PersonDetail:
    person = await logic.merge_persons(conn, data.records, op)
    await commit(conn, op)
    return await logic.read_person(conn, person)


@router.post(
    "/_reconcile",
    summary="Find persons matching names and context",
    dependencies=[PERSON_READ],
)
async def reconcile_persons(conn: ConnDep, query: ReconcileQuery) -> Page[PersonHit]:
    results, total = await logic.reconcile_persons(conn, query)
    return Page(results=results, total=total, limit=query.limit, offset=query.offset)


@router.get(
    "/{person_id}/exposure",
    summary="The regimes that apply to a person on a day, and their retention",
    dependencies=[PERSON_READ],
)
async def person_exposure(
    conn: ConnDep,
    authz: AuthzDep,
    person_id: int,
    as_of: AsOfQuery = None,
    regime: Annotated[
        list[str] | None,
        Query(description="Narrow the regimes to any of these codes."),
    ] = None,
) -> PersonExposure:
    """A restricted person's exposure is read only by callers who may decide about
    them."""
    person = await logic.get_person(conn, person_id)
    removal.require_visible(authz, person)
    return await exposure.person_exposure(
        conn, person, as_of or exposure.today(), regime
    )


@router.post(
    "/{person_id}/_restrict",
    summary="Restrict a person while a dispute is open",
    description=(
        "The person's data is kept but not used, and the status sweep leaves them "
        "alone until the restriction is lifted. Admin only."
    ),
    dependencies=[PERSON_REMOVE, NOTE],
)
async def restrict_person(
    conn: ConnDep, op: OperationDep, person_id: int
) -> PersonDetail:
    person = await removal.restrict_person(conn, person_id, op)
    await commit(conn, op)
    return await logic.read_person(conn, person)


@router.post(
    "/{person_id}/_suppress",
    summary="Suppress a person after a successful objection or erasure",
    description=(
        "Deletes the person's facts and label at once, keeps the years of their "
        "life dates, their records and their tenures, and refuses any later write "
        "to the person. Admin only."
    ),
    dependencies=[PERSON_REMOVE, NOTE],
)
async def suppress_person(
    conn: ConnDep, op: OperationDep, person_id: int
) -> PersonDetail:
    person = await removal.suppress_person(conn, person_id, op)
    await commit(conn, op)
    return await logic.read_person(conn, person)


@router.post(
    "/{person_id}/_release",
    summary="Lift a person's restriction or suppression",
    description=(
        "The person takes the status their exposure gives today, active or lapsed. "
        "Admin only."
    ),
    dependencies=[PERSON_REMOVE, NOTE],
)
async def release_person(
    conn: ConnDep, op: OperationDep, person_id: int
) -> PersonDetail:
    person = await removal.release_person(conn, person_id, exposure.today(), op)
    await commit(conn, op)
    return await logic.read_person(conn, person)


@router.get("/{person_id}", summary="Get a person by id", dependencies=[PERSON_READ])
async def get_person(conn: ConnDep, authz: AuthzDep, person_id: int) -> PersonDetail:
    person = await logic.get_person(conn, person_id)
    return await answer(conn, authz, person)


@router.get(
    "/r/{namespace}/{key}",
    summary="Get a person by record key",
    dependencies=[PERSON_READ],
)
async def get_person_by_key(
    conn: ConnDep, authz: AuthzDep, namespace: str, key: str
) -> PersonDetail:
    person = await logic.get_person_by_key(conn, namespace, key)
    return await answer(conn, authz, person)


@router.patch(
    "/r/{namespace}/{key}",
    summary="Create or update a person by record key",
    responses={status.HTTP_201_CREATED: {"model": PersonDetail}},
    dependencies=[PERSON_WRITE],
)
async def write_person(
    conn: ConnDep,
    namespace: str,
    key: str,
    data: PersonWrite,
    response: Response,
    op: OperationDep,
) -> PersonDetail:
    person, created = await logic.write_person(conn, namespace, key, data, op)
    await commit(conn, op)
    if created:
        response.status_code = status.HTTP_201_CREATED
    return await answer(conn, op.authz, person)


@router.delete(
    "/{person_id}",
    summary="Delete a person by id",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[PERSON_WRITE, NOTE],
)
async def delete_person(conn: ConnDep, op: OperationDep, person_id: int) -> None:
    await logic.delete_person(conn, person_id, op)
    await commit(conn, op)


@router.delete(
    "/r/{namespace}/{key}",
    summary="Delete a person by record key",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[PERSON_WRITE, NOTE],
)
async def delete_person_by_key(
    conn: ConnDep, op: OperationDep, namespace: str, key: str
) -> None:
    person = await logic.get_person_by_key(conn, namespace, key)
    await logic.delete_person(conn, person.id, op)
    await commit(conn, op)


add_fact_routes(router, person_table)
add_history_route(router, person_table)
