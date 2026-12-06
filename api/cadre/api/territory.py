from typing import Annotated

from fastapi import APIRouter, Query, Response, status

from cadre.db import SessionDep
from cadre.logic import territory as logic
from cadre.shapes.common import Page
from cadre.shapes.territory import TerritoryRead, TerritoryWrite

router = APIRouter(prefix="/territories", tags=["Territories"])

LimitQuery = Annotated[int, Query(ge=1, le=1000)]
OffsetQuery = Annotated[int, Query(ge=0)]


@router.get("", summary="List territories")
async def list_territories(
    session: SessionDep, limit: LimitQuery = 100, offset: OffsetQuery = 0
) -> Page[TerritoryRead]:
    rows, total = await logic.list_territories(session, limit, offset)
    results = await logic.read_territories(session, rows)
    return Page(results=results, total=total, limit=limit, offset=offset)


@router.get("/{territory_id}", summary="Get a territory by id")
async def get_territory(session: SessionDep, territory_id: int) -> TerritoryRead:
    territory = await logic.get_territory(session, territory_id)
    return await logic.read_territory(session, territory)


@router.get("/r/{namespace}/{key}", summary="Get a territory by record key")
async def get_territory_by_key(
    session: SessionDep, namespace: str, key: str
) -> TerritoryRead:
    territory = await logic.get_territory_by_key(session, namespace, key)
    return await logic.read_territory(session, territory)


@router.put(
    "/r/{namespace}/{key}",
    summary="Create or update a territory by record key",
    responses={status.HTTP_201_CREATED: {"model": TerritoryRead}},
)
async def write_territory(
    session: SessionDep,
    namespace: str,
    key: str,
    data: TerritoryWrite,
    response: Response,
) -> TerritoryRead:
    territory, created = await logic.write_territory(session, namespace, key, data)
    await session.commit()
    if created:
        response.status_code = status.HTTP_201_CREATED
    return await logic.read_territory(session, territory)
