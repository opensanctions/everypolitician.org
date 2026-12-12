"""Audit routes: the history of one resource, read by admin only."""

from typing import Annotated

from fastapi import APIRouter, Path
from sqlalchemy import Table

from cadre.api.params import LimitQuery, OffsetQuery
from cadre.authz import Action, Resource, requires
from cadre.db import ConnDep
from cadre.logic.audit import read_history
from cadre.shapes.audit import EventRead
from cadre.shapes.common import Page

AUDIT_READ = requires(Resource.audit, Action.read)
HISTORY_DESCRIPTION = (
    "The write calls that touched the resource, newest first. A tombstone's history "
    "is read at its own id and holds the merge that ended it, which the survivor's "
    "history holds too. A deleted resource keeps its history. Admin only."
)


def add_history_route(router: APIRouter, table: Table) -> None:
    """Add the history of one resource by id to a record-addressed resource's router."""
    resource = table.name

    @router.get(
        f"/{{{resource}_id}}/history",
        summary=f"The history of a {resource}",
        description=HISTORY_DESCRIPTION,
        dependencies=[AUDIT_READ],
    )
    async def history(
        conn: ConnDep,
        resource_id: Annotated[int, Path(alias=f"{resource}_id")],
        limit: LimitQuery = 100,
        offset: OffsetQuery = 0,
    ) -> Page[EventRead]:
        results, total = await read_history(
            conn, resource, str(resource_id), limit, offset
        )
        return Page(results=results, total=total, limit=limit, offset=offset)


def add_coded_history_route(router: APIRouter, table: Table) -> None:
    """Add the history of one resource by code to a coded resource's router."""
    resource = table.name

    @router.get(
        "/{code}/history",
        summary=f"The history of a {resource.replace('_', ' ')}",
        description=HISTORY_DESCRIPTION,
        dependencies=[AUDIT_READ],
    )
    async def history(
        conn: ConnDep, code: str, limit: LimitQuery = 100, offset: OffsetQuery = 0
    ) -> Page[EventRead]:
        results, total = await read_history(conn, resource, code, limit, offset)
        return Page(results=results, total=total, limit=limit, offset=offset)
