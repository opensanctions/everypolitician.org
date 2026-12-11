from typing import Annotated

from fastapi import APIRouter, Query, Response, status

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
from cadre.authz import Action, Resource, requires
from cadre.db import ConnDep
from cadre.exc import NotFound
from cadre.logic import exposure
from cadre.logic import tenure as logic
from cadre.logic.operation import commit
from cadre.model import TenureStatus, tenure_table
from cadre.shapes.common import MergeWrite, Page
from cadre.shapes.exposure import TenureExposure
from cadre.shapes.tenure import TenureDetail, TenureRead, TenureWrite

TENURE_READ = requires(Resource.tenure, Action.read)
TENURE_WRITE = requires(Resource.tenure, Action.write)

router = APIRouter(prefix="/tenures", tags=["Tenures"])


@router.get("", summary="List tenures", dependencies=[TENURE_READ])
async def list_tenures(
    conn: ConnDep,
    limit: LimitQuery = 100,
    offset: OffsetQuery = 0,
    person: Annotated[
        list[int] | None, Query(description="Of any of these persons, by id")
    ] = None,
    position: Annotated[
        list[int] | None, Query(description="Of any of these positions, by id")
    ] = None,
    tenure_status: Annotated[
        list[TenureStatus] | None,
        Query(alias="status", description="In any of these statuses, as stored"),
    ] = None,
) -> Page[TenureRead]:
    rows, total = await logic.list_tenures(
        conn,
        limit,
        offset,
        persons=person,
        positions=position,
        statuses=tenure_status,
    )
    results = await logic.read_tenures(conn, rows)
    return Page(results=results, total=total, limit=limit, offset=offset)


@router.post(
    "/_merge",
    summary="Merge tenures into one",
    description=MERGE_DESCRIPTION,
    dependencies=[TENURE_WRITE],
)
async def merge_tenures(
    conn: ConnDep, op: OperationDep, data: MergeWrite
) -> TenureDetail:
    tenure = await logic.merge_tenures(conn, data.records, op)
    await commit(conn, op)
    return await logic.read_tenure(conn, tenure)


@router.get(
    "/{tenure_id}/exposure",
    summary="What each rule says about a tenure on a day, and its retention",
    dependencies=[TENURE_READ],
)
async def tenure_exposure(
    conn: ConnDep, tenure_id: int, as_of: AsOfQuery = None
) -> TenureExposure:
    tenure = await logic.get_tenure(conn, tenure_id)
    answer = await exposure.tenure_exposure(conn, tenure, as_of or exposure.today())
    if answer is None:
        raise NotFound(f"Tenure {tenure_id} names a position nothing holds")
    return answer


@router.get("/{tenure_id}", summary="Get a tenure by id", dependencies=[TENURE_READ])
async def get_tenure(conn: ConnDep, tenure_id: int) -> TenureDetail:
    tenure = await logic.get_tenure(conn, tenure_id)
    return await logic.read_tenure(conn, tenure)


@router.get(
    "/r/{namespace}/{key}",
    summary="Get a tenure by record key",
    dependencies=[TENURE_READ],
)
async def get_tenure_by_key(conn: ConnDep, namespace: str, key: str) -> TenureDetail:
    tenure = await logic.get_tenure_by_key(conn, namespace, key)
    return await logic.read_tenure(conn, tenure)


@router.patch(
    "/r/{namespace}/{key}",
    summary="Create or update a tenure by record key",
    responses={status.HTTP_201_CREATED: {"model": TenureDetail}},
    dependencies=[TENURE_WRITE],
)
async def write_tenure(
    conn: ConnDep,
    namespace: str,
    key: str,
    data: TenureWrite,
    response: Response,
    op: OperationDep,
) -> TenureDetail:
    """A key no tenure holds creates one and folds it into its one structural match
    among the live tenures of the pair, answering 200 for the fold and 201 otherwise."""
    tenure, created = await logic.write_tenure(conn, namespace, key, data, op)
    await commit(conn, op)
    if created:
        response.status_code = status.HTTP_201_CREATED
    return await logic.read_tenure(conn, tenure)


@router.delete(
    "/{tenure_id}",
    summary="Delete a tenure by id",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[TENURE_WRITE, NOTE],
)
async def delete_tenure(conn: ConnDep, op: OperationDep, tenure_id: int) -> None:
    await logic.delete_tenure(conn, tenure_id, op)
    await commit(conn, op)


@router.delete(
    "/r/{namespace}/{key}",
    summary="Delete a tenure by record key",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[TENURE_WRITE, NOTE],
)
async def delete_tenure_by_key(
    conn: ConnDep, op: OperationDep, namespace: str, key: str
) -> None:
    tenure = await logic.get_tenure_by_key(conn, namespace, key)
    await logic.delete_tenure(conn, tenure.id, op)
    await commit(conn, op)


add_fact_routes(router, tenure_table)
add_history_route(router, tenure_table)
