"""Fact routes: one record's fact set on every resource, and retiring facts by id."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import Table

from cadre.auth import require_account
from cadre.db import ConnDep
from cadre.logic import fact as logic
from cadre.shapes.fact import FactIds, RecordFactRead

# Any account may retire any fact until fact state is designed.
AUTHENTICATED = [Depends(require_account)]

router = APIRouter(prefix="/facts", tags=["Facts"])


def add_fact_routes(router: APIRouter, table: Table) -> None:
    """Add the routes on one record's facts to a record-addressed resource's router."""
    noun = table.name

    @router.get(
        "/r/{namespace}/{key}/facts", summary=f"List the facts of a {noun} record"
    )
    async def list_record_facts(
        conn: ConnDep,
        namespace: str,
        key: str,
        include_deleted: Annotated[
            bool, Query(description="Include retired facts")
        ] = False,
    ) -> dict[str, list[RecordFactRead]]:
        return await logic.list_record_facts(
            conn, table, namespace, key, include_deleted
        )

    @router.delete(
        "/r/{namespace}/{key}/facts",
        summary=f"Retire the facts of a {noun} record",
        status_code=status.HTTP_204_NO_CONTENT,
        dependencies=AUTHENTICATED,
    )
    async def retire_record_facts(conn: ConnDep, namespace: str, key: str) -> None:
        await logic.retire_record_facts(conn, table, namespace, key)
        await conn.commit()


@router.delete(
    "/{fact_id}",
    summary="Retire a fact",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=AUTHENTICATED,
)
async def retire_fact(conn: ConnDep, fact_id: int) -> None:
    await logic.retire_facts(conn, [fact_id], batch=False)
    await conn.commit()


@router.post(
    "/_delete",
    summary="Retire several facts",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=AUTHENTICATED,
)
async def retire_facts(conn: ConnDep, data: FactIds) -> None:
    await logic.retire_facts(conn, data.ids)
    await conn.commit()
