from typing import Annotated

from fastapi import APIRouter, Query, Response, status

from cadre.api.params import LimitQuery, OffsetQuery, OperationDep
from cadre.authz import Action, Resource, requires
from cadre.db import ConnDep
from cadre.logic import position_page as logic
from cadre.logic.operation import commit
from cadre.logic.position import get_position_by_key
from cadre.model import PageStatus, PositionPage
from cadre.shapes.common import Page
from cadre.shapes.position_page import PositionPageWrite

POSITION_READ = requires(Resource.position, Action.read)
POSITION_WRITE = requires(Resource.position, Action.write)

router = APIRouter(tags=["Position pages"])


@router.get(
    "/position-pages", summary="List position pages", dependencies=[POSITION_READ]
)
async def list_pages(
    conn: ConnDep,
    limit: LimitQuery = 100,
    offset: OffsetQuery = 0,
    page_status: Annotated[
        list[PageStatus] | None,
        Query(alias="status", description="In any of these statuses"),
    ] = None,
) -> Page[PositionPage]:
    """The paged queue of the page workflow across every position."""
    results, total = await logic.list_pages(conn, limit, offset, statuses=page_status)
    return Page(results=results, total=total, limit=limit, offset=offset)


@router.get(
    "/positions/{position_id}/pages",
    summary="List a position's pages",
    dependencies=[POSITION_READ],
)
async def list_position_pages(conn: ConnDep, position_id: int) -> list[PositionPage]:
    return await logic.list_position_pages(conn, position_id)


@router.get(
    "/positions/r/{namespace}/{key}/pages",
    summary="List a position's pages by record key",
    dependencies=[POSITION_READ],
)
async def list_position_pages_by_key(
    conn: ConnDep, namespace: str, key: str
) -> list[PositionPage]:
    position = await get_position_by_key(conn, namespace, key)
    return await logic.list_position_pages(conn, position.id)


@router.patch(
    "/positions/r/{namespace}/{key}/pages",
    summary="Create or update a position's page by URL",
    responses={status.HTTP_201_CREATED: {"model": PositionPage}},
    dependencies=[POSITION_WRITE],
)
async def write_page(
    conn: ConnDep,
    namespace: str,
    key: str,
    data: PositionPageWrite,
    response: Response,
    op: OperationDep,
) -> PositionPage:
    """Upsert the page on (position, URL): 201 when it is new, 200 otherwise, changing
    only the fields given. There is no delete; pages go with their position."""
    page, created = await logic.write_page(conn, namespace, key, data, op)
    await commit(conn, op)
    if created:
        response.status_code = status.HTTP_201_CREATED
    return page
