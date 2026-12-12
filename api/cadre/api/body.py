from typing import Annotated

from fastapi import APIRouter, Query, Response, status

from cadre.api.audit import add_history_route
from cadre.api.fact import add_fact_routes
from cadre.api.params import (
    MERGE_DESCRIPTION,
    NOTE,
    LimitQuery,
    OffsetQuery,
    OperationDep,
)
from cadre.authz import Action, Resource, requires
from cadre.db import ConnDep
from cadre.logic import body as logic
from cadre.logic.operation import commit
from cadre.model import body_table
from cadre.shapes.body import BodyDetail, BodyHit, BodyRead, BodyWrite
from cadre.shapes.common import MergeWrite, Page
from cadre.shapes.reconcile import ReconcileQuery

BODY_READ = requires(Resource.body, Action.read)
BODY_WRITE = requires(Resource.body, Action.write)

router = APIRouter(prefix="/bodies", tags=["Bodies"])


@router.get("", summary="List bodies", dependencies=[BODY_READ])
async def list_bodies(
    conn: ConnDep,
    limit: LimitQuery = 100,
    offset: OffsetQuery = 0,
    territory: Annotated[
        list[int] | None, Query(description="In any of these territories, by id")
    ] = None,
    body_type: Annotated[
        list[str] | None, Query(description="Of any of these body types")
    ] = None,
    parent: Annotated[
        list[int] | None, Query(description="Part of any of these bodies, by id")
    ] = None,
) -> Page[BodyRead]:
    rows, total = await logic.list_bodies(
        conn,
        limit,
        offset,
        territories=territory,
        body_types=body_type,
        parents=parent,
    )
    results = await logic.read_bodies(conn, rows)
    return Page(results=results, total=total, limit=limit, offset=offset)


@router.post(
    "/_merge",
    summary="Merge bodies into one",
    description=MERGE_DESCRIPTION,
    dependencies=[BODY_WRITE],
)
async def merge_bodies(conn: ConnDep, op: OperationDep, data: MergeWrite) -> BodyDetail:
    body = await logic.merge_bodies(conn, data.records, op)
    await commit(conn, op)
    return await logic.read_body(conn, body)


@router.post(
    "/_reconcile",
    summary="Find bodies matching names and context",
    dependencies=[BODY_READ],
)
async def reconcile_bodies(conn: ConnDep, query: ReconcileQuery) -> Page[BodyHit]:
    results, total = await logic.reconcile_bodies(conn, query)
    return Page(results=results, total=total, limit=query.limit, offset=query.offset)


@router.get("/{body_id}", summary="Get a body by id", dependencies=[BODY_READ])
async def get_body(conn: ConnDep, body_id: int) -> BodyDetail:
    return await logic.read_body(conn, await logic.get_body(conn, body_id))


@router.get(
    "/r/{namespace}/{key}", summary="Get a body by record key", dependencies=[BODY_READ]
)
async def get_body_by_key(conn: ConnDep, namespace: str, key: str) -> BodyDetail:
    body = await logic.get_body_by_key(conn, namespace, key)
    return await logic.read_body(conn, body)


@router.patch(
    "/r/{namespace}/{key}",
    summary="Create or update a body by record key",
    responses={status.HTTP_201_CREATED: {"model": BodyDetail}},
    dependencies=[BODY_WRITE],
)
async def write_body(
    conn: ConnDep,
    namespace: str,
    key: str,
    data: BodyWrite,
    response: Response,
    op: OperationDep,
) -> BodyDetail:
    body, created = await logic.write_body(conn, namespace, key, data, op)
    await commit(conn, op)
    if created:
        response.status_code = status.HTTP_201_CREATED
    return await logic.read_body(conn, body)


@router.delete(
    "/{body_id}",
    summary="Delete a body by id",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[BODY_WRITE, NOTE],
)
async def delete_body(conn: ConnDep, op: OperationDep, body_id: int) -> None:
    await logic.delete_body(conn, body_id, op)
    await commit(conn, op)


@router.delete(
    "/r/{namespace}/{key}",
    summary="Delete a body by record key",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[BODY_WRITE, NOTE],
)
async def delete_body_by_key(
    conn: ConnDep, op: OperationDep, namespace: str, key: str
) -> None:
    body = await logic.get_body_by_key(conn, namespace, key)
    await logic.delete_body(conn, body.id, op)
    await commit(conn, op)


add_fact_routes(router, body_table)
add_history_route(router, body_table)
