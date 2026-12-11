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
from cadre.logic import exposure
from cadre.logic import position as logic
from cadre.logic.operation import commit
from cadre.model import PositionSuccessor, position_table
from cadre.shapes.common import MergeWrite, Page
from cadre.shapes.exposure import PositionExposure
from cadre.shapes.position import (
    PositionDetail,
    PositionHit,
    PositionRead,
    PositionWrite,
    SuccessorWrite,
)
from cadre.shapes.reconcile import ReconcileQuery

POSITION_READ = requires(Resource.position, Action.read)
POSITION_WRITE = requires(Resource.position, Action.write)

router = APIRouter(prefix="/positions", tags=["Positions"])


@router.get("", summary="List positions", dependencies=[POSITION_READ])
async def list_positions(
    conn: ConnDep,
    limit: LimitQuery = 100,
    offset: OffsetQuery = 0,
    territory: Annotated[
        list[int] | None, Query(description="In any of these territories, by id")
    ] = None,
    body: Annotated[
        list[int] | None, Query(description="In any of these bodies, by id")
    ] = None,
    position_type: Annotated[
        list[str] | None, Query(description="Of any of these position types")
    ] = None,
    aligned: Annotated[
        bool | None, Query(description="With a position type, or without one")
    ] = None,
) -> Page[PositionRead]:
    rows, total = await logic.list_positions(
        conn,
        limit,
        offset,
        territories=territory,
        bodies=body,
        position_types=position_type,
        aligned=aligned,
    )
    results = await logic.read_positions(conn, rows)
    return Page(results=results, total=total, limit=limit, offset=offset)


@router.get(
    "/{position_id}/exposure",
    summary="The rules, regimes and topics of a position",
    dependencies=[POSITION_READ],
)
async def position_exposure(conn: ConnDep, position_id: int) -> PositionExposure:
    position = await logic.get_position(conn, position_id)
    return await exposure.position_exposure(conn, position)


@router.post(
    "/_merge",
    summary="Merge positions into one",
    description=MERGE_DESCRIPTION,
    dependencies=[POSITION_WRITE],
)
async def merge_positions(
    conn: ConnDep, op: OperationDep, data: MergeWrite
) -> PositionDetail:
    position = await logic.merge_positions(conn, data.records, op)
    await commit(conn, op)
    return await logic.read_position(conn, position)


@router.post(
    "/_reconcile",
    summary="Find positions matching names and context",
    dependencies=[POSITION_READ],
)
async def reconcile_positions(
    conn: ConnDep, query: ReconcileQuery
) -> Page[PositionHit]:
    results, total = await logic.reconcile_positions(conn, query)
    return Page(results=results, total=total, limit=query.limit, offset=query.offset)


@router.get(
    "/{position_id}", summary="Get a position by id", dependencies=[POSITION_READ]
)
async def get_position(conn: ConnDep, position_id: int) -> PositionDetail:
    position = await logic.get_position(conn, position_id)
    return await logic.read_position(conn, position)


@router.get(
    "/r/{namespace}/{key}",
    summary="Get a position by record key",
    dependencies=[POSITION_READ],
)
async def get_position_by_key(
    conn: ConnDep, namespace: str, key: str
) -> PositionDetail:
    position = await logic.get_position_by_key(conn, namespace, key)
    return await logic.read_position(conn, position)


@router.patch(
    "/r/{namespace}/{key}",
    summary="Create or update a position by record key",
    responses={status.HTTP_201_CREATED: {"model": PositionDetail}},
    dependencies=[POSITION_WRITE],
)
async def write_position(
    conn: ConnDep,
    namespace: str,
    key: str,
    data: PositionWrite,
    response: Response,
    op: OperationDep,
) -> PositionDetail:
    position, created = await logic.write_position(conn, namespace, key, data, op)
    await commit(conn, op)
    if created:
        response.status_code = status.HTTP_201_CREATED
    return await logic.read_position(conn, position)


@router.delete(
    "/{position_id}",
    summary="Delete a position by id",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[POSITION_WRITE, NOTE],
)
async def delete_position(conn: ConnDep, op: OperationDep, position_id: int) -> None:
    await logic.delete_position(conn, position_id, op)
    await commit(conn, op)


@router.delete(
    "/r/{namespace}/{key}",
    summary="Delete a position by record key",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[POSITION_WRITE, NOTE],
)
async def delete_position_by_key(
    conn: ConnDep, op: OperationDep, namespace: str, key: str
) -> None:
    position = await logic.get_position_by_key(conn, namespace, key)
    await logic.delete_position(conn, position.id, op)
    await commit(conn, op)


@router.get(
    "/{position_id}/successors",
    summary="List a position's successors",
    dependencies=[POSITION_READ],
)
async def list_successors(conn: ConnDep, position_id: int) -> list[PositionSuccessor]:
    return await logic.list_successors(conn, position_id)


@router.get(
    "/{position_id}/predecessors",
    summary="List a position's predecessors",
    dependencies=[POSITION_READ],
)
async def list_predecessors(conn: ConnDep, position_id: int) -> list[PositionSuccessor]:
    return await logic.list_predecessors(conn, position_id)


@router.get(
    "/r/{namespace}/{key}/successors",
    summary="List a position's successors by record key",
    dependencies=[POSITION_READ],
)
async def list_successors_by_key(
    conn: ConnDep, namespace: str, key: str
) -> list[PositionSuccessor]:
    position = await logic.get_position_by_key(conn, namespace, key)
    return await logic.list_successors(conn, position.id)


@router.get(
    "/r/{namespace}/{key}/predecessors",
    summary="List a position's predecessors by record key",
    dependencies=[POSITION_READ],
)
async def list_predecessors_by_key(
    conn: ConnDep, namespace: str, key: str
) -> list[PositionSuccessor]:
    position = await logic.get_position_by_key(conn, namespace, key)
    return await logic.list_predecessors(conn, position.id)


@router.patch(
    "/r/{namespace}/{key}/successors",
    summary="Link a position to its successor",
    responses={status.HTTP_201_CREATED: {"model": PositionSuccessor}},
    dependencies=[POSITION_WRITE],
)
async def write_successor(
    conn: ConnDep,
    op: OperationDep,
    namespace: str,
    key: str,
    data: SuccessorWrite,
    response: Response,
) -> PositionSuccessor:
    """Upsert the link on its pair: 201 when it is new, 200 otherwise, changing only
    the fields given. A position is never its own successor, and the link moves
    `changed_at` on both positions."""
    link, created = await logic.write_successor(conn, namespace, key, data, op)
    await commit(conn, op)
    if created:
        response.status_code = status.HTTP_201_CREATED
    return link


@router.delete(
    "/{position_id}/successors/{successor_id}",
    summary="Unlink a position from its successor",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[POSITION_WRITE, NOTE],
)
async def delete_successor(
    conn: ConnDep, op: OperationDep, position_id: int, successor_id: int
) -> None:
    """Remove the link; 404 when there is none. A position is not deleted while a
    link names it at either end."""
    await logic.delete_successor(conn, position_id, successor_id, op)
    await commit(conn, op)


add_fact_routes(router, position_table)
add_history_route(router, position_table)
