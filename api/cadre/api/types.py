from typing import Annotated

from fastapi import APIRouter, Query, Response, status

from cadre.api.audit import add_coded_history_route
from cadre.api.params import NOTE, LimitQuery, OffsetQuery, OperationDep
from cadre.authz import Action, Resource, requires
from cadre.db import ConnDep
from cadre.logic import types as logic
from cadre.logic.operation import commit
from cadre.model import BodyType, PositionType, body_type_table, position_type_table
from cadre.shapes.common import Page
from cadre.shapes.reconcile import CodedReconcileQuery
from cadre.shapes.types import (
    BodyTypeHit,
    BodyTypeWrite,
    PositionTypeHit,
    PositionTypeWrite,
)

BODY_TYPE_READ = requires(Resource.body_type, Action.read)
BODY_TYPE_WRITE = requires(Resource.body_type, Action.write)
POSITION_TYPE_READ = requires(Resource.position_type, Action.read)
POSITION_TYPE_WRITE = requires(Resource.position_type, Action.write)

body_type_router = APIRouter(prefix="/body-types", tags=["Body types"])
position_type_router = APIRouter(prefix="/position-types", tags=["Position types"])


@body_type_router.get("", summary="List body types", dependencies=[BODY_TYPE_READ])
async def list_body_types(
    conn: ConnDep, limit: LimitQuery = 100, offset: OffsetQuery = 0
) -> Page[BodyType]:
    results, total = await logic.list_body_types(conn, limit, offset)
    return Page(results=results, total=total, limit=limit, offset=offset)


@body_type_router.post(
    "/_reconcile",
    summary="Find body types matching names and context",
    dependencies=[BODY_TYPE_READ],
)
async def reconcile_body_types(
    conn: ConnDep, query: CodedReconcileQuery
) -> Page[BodyTypeHit]:
    results, total = await logic.reconcile_body_types(conn, query)
    return Page(results=results, total=total, limit=query.limit, offset=query.offset)


@body_type_router.get(
    "/{code}", summary="Get a body type", dependencies=[BODY_TYPE_READ]
)
async def get_body_type(conn: ConnDep, code: str) -> BodyType:
    return await logic.get_body_type(conn, code)


@body_type_router.patch(
    "/{code}",
    summary="Create or update a body type",
    responses={status.HTTP_201_CREATED: {"model": BodyType}},
    dependencies=[BODY_TYPE_WRITE],
)
async def write_body_type(
    conn: ConnDep, op: OperationDep, code: str, data: BodyTypeWrite, response: Response
) -> BodyType:
    body_type, created = await logic.write_body_type(conn, code, data, op)
    await commit(conn, op)
    if created:
        response.status_code = status.HTTP_201_CREATED
    return body_type


@body_type_router.delete(
    "/{code}",
    summary="Delete a body type",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[BODY_TYPE_WRITE, NOTE],
)
async def delete_body_type(conn: ConnDep, op: OperationDep, code: str) -> None:
    await logic.delete_body_type(conn, code, op)
    await commit(conn, op)


@position_type_router.get(
    "", summary="List position types", dependencies=[POSITION_TYPE_READ]
)
async def list_position_types(
    conn: ConnDep,
    limit: LimitQuery = 100,
    offset: OffsetQuery = 0,
    rule: Annotated[
        list[str] | None, Query(description="Linked by any of these")
    ] = None,
    regime: Annotated[
        list[str] | None, Query(description="Linked by a rule of any of these")
    ] = None,
) -> Page[PositionType]:
    results, total = await logic.list_position_types(
        conn, limit, offset, rules=rule, regimes=regime
    )
    return Page(results=results, total=total, limit=limit, offset=offset)


@position_type_router.post(
    "/_reconcile",
    summary="Find position types matching names and context",
    dependencies=[POSITION_TYPE_READ],
)
async def reconcile_position_types(
    conn: ConnDep, query: CodedReconcileQuery
) -> Page[PositionTypeHit]:
    results, total = await logic.reconcile_position_types(conn, query)
    return Page(results=results, total=total, limit=query.limit, offset=query.offset)


@position_type_router.get(
    "/{code}", summary="Get a position type", dependencies=[POSITION_TYPE_READ]
)
async def get_position_type(conn: ConnDep, code: str) -> PositionType:
    return await logic.get_position_type(conn, code)


@position_type_router.patch(
    "/{code}",
    summary="Create or update a position type",
    responses={status.HTTP_201_CREATED: {"model": PositionType}},
    dependencies=[POSITION_TYPE_WRITE],
)
async def write_position_type(
    conn: ConnDep,
    op: OperationDep,
    code: str,
    data: PositionTypeWrite,
    response: Response,
) -> PositionType:
    position_type, created = await logic.write_position_type(conn, code, data, op)
    await commit(conn, op)
    if created:
        response.status_code = status.HTTP_201_CREATED
    return position_type


@position_type_router.delete(
    "/{code}",
    summary="Delete a position type",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[POSITION_TYPE_WRITE, NOTE],
)
async def delete_position_type(conn: ConnDep, op: OperationDep, code: str) -> None:
    await logic.delete_position_type(conn, code, op)
    await commit(conn, op)


add_coded_history_route(body_type_router, body_type_table)
add_coded_history_route(position_type_router, position_type_table)
