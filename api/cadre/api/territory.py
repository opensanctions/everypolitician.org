from fastapi import APIRouter, Response, status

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
from cadre.logic import territory as logic
from cadre.logic.operation import commit
from cadre.model import territory_table
from cadre.shapes.common import MergeWrite, Page
from cadre.shapes.reconcile import ReconcileQuery
from cadre.shapes.territory import (
    TerritoryDetail,
    TerritoryHit,
    TerritoryRead,
    TerritoryWrite,
)

TERRITORY_READ = requires(Resource.territory, Action.read)
TERRITORY_WRITE = requires(Resource.territory, Action.write)

router = APIRouter(prefix="/territories", tags=["Territories"])


@router.get("", summary="List territories", dependencies=[TERRITORY_READ])
async def list_territories(
    conn: ConnDep, limit: LimitQuery = 100, offset: OffsetQuery = 0
) -> Page[TerritoryRead]:
    rows, total = await logic.list_territories(conn, limit, offset)
    results = await logic.read_territories(conn, rows)
    return Page(results=results, total=total, limit=limit, offset=offset)


@router.post(
    "/_merge",
    summary="Merge territories into one",
    description=MERGE_DESCRIPTION,
    dependencies=[TERRITORY_WRITE],
)
async def merge_territories(
    conn: ConnDep, op: OperationDep, data: MergeWrite
) -> TerritoryDetail:
    territory = await logic.merge_territories(conn, data.records, op)
    await commit(conn, op)
    return await logic.read_territory(conn, territory)


@router.post(
    "/_reconcile",
    summary="Find territories matching names and context",
    dependencies=[TERRITORY_READ],
)
async def reconcile_territories(
    conn: ConnDep, query: ReconcileQuery
) -> Page[TerritoryHit]:
    results, total = await logic.reconcile_territories(conn, query)
    return Page(results=results, total=total, limit=query.limit, offset=query.offset)


@router.get(
    "/{territory_id}", summary="Get a territory by id", dependencies=[TERRITORY_READ]
)
async def get_territory(conn: ConnDep, territory_id: int) -> TerritoryDetail:
    territory = await logic.get_territory(conn, territory_id)
    return await logic.read_territory(conn, territory)


@router.get(
    "/r/{namespace}/{key}",
    summary="Get a territory by record key",
    dependencies=[TERRITORY_READ],
)
async def get_territory_by_key(
    conn: ConnDep, namespace: str, key: str
) -> TerritoryDetail:
    territory = await logic.get_territory_by_key(conn, namespace, key)
    return await logic.read_territory(conn, territory)


@router.patch(
    "/r/{namespace}/{key}",
    summary="Create or update a territory by record key",
    responses={status.HTTP_201_CREATED: {"model": TerritoryDetail}},
    dependencies=[TERRITORY_WRITE],
)
async def write_territory(
    conn: ConnDep,
    namespace: str,
    key: str,
    data: TerritoryWrite,
    response: Response,
    op: OperationDep,
) -> TerritoryDetail:
    territory, created = await logic.write_territory(conn, namespace, key, data, op)
    await commit(conn, op)
    if created:
        response.status_code = status.HTTP_201_CREATED
    return await logic.read_territory(conn, territory)


@router.delete(
    "/{territory_id}",
    summary="Delete a territory by id",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[TERRITORY_WRITE, NOTE],
)
async def delete_territory(conn: ConnDep, op: OperationDep, territory_id: int) -> None:
    await logic.delete_territory(conn, territory_id, op)
    await commit(conn, op)


@router.delete(
    "/r/{namespace}/{key}",
    summary="Delete a territory by record key",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[TERRITORY_WRITE, NOTE],
)
async def delete_territory_by_key(
    conn: ConnDep, op: OperationDep, namespace: str, key: str
) -> None:
    territory = await logic.get_territory_by_key(conn, namespace, key)
    await logic.delete_territory(conn, territory.id, op)
    await commit(conn, op)


add_fact_routes(router, territory_table)
add_history_route(router, territory_table)
