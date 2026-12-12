"""Body types and position types: reading, writing and deleting them by code."""

from sqlalchemy import ColumnElement, select
from sqlalchemy.ext.asyncio import AsyncConnection

from cadre.logic import coded
from cadre.logic.operation import Operation
from cadre.logic.reconcile import (
    index_body_type,
    index_position_type,
    reconcile_coded_rows,
)
from cadre.logic.world import bump_world
from cadre.model import (
    BodyType,
    PositionType,
    body_type_table,
    position_type_rule_table,
    position_type_table,
    rule_table,
)
from cadre.shapes.reconcile import CodedReconcileQuery
from cadre.shapes.types import (
    BodyTypeHit,
    BodyTypeWrite,
    PositionTypeHit,
    PositionTypeWrite,
)


async def get_body_type(conn: AsyncConnection, code: str) -> BodyType:
    return BodyType(**await coded.fetch(conn, body_type_table, code))


async def list_body_types(
    conn: AsyncConnection, limit: int, offset: int
) -> tuple[list[BodyType], int]:
    rows, total = await coded.fetch_page(conn, body_type_table, [], limit, offset)
    return [BodyType(**row) for row in rows], total


async def write_body_type(
    conn: AsyncConnection, code: str, data: BodyTypeWrite, op: Operation
) -> tuple[BodyType, bool]:
    """Create a body type or change the fields the write gives."""
    creating = not await coded.exists(conn, body_type_table, code)
    columns = data.given(creating)
    row, created = await coded.upsert(conn, body_type_table, code, columns, op)
    await index_body_type(conn, code)
    await bump_world(conn)
    return BodyType(**row), created


async def reconcile_body_types(
    conn: AsyncConnection, query: CodedReconcileQuery
) -> tuple[list[BodyTypeHit], int]:
    """Rank body types against the query; returns one page of hits and the total."""
    rows, scores, total = await reconcile_coded_rows(conn, body_type_table, query)
    return [BodyTypeHit(**row, score=scores[row["code"]]) for row in rows], total


async def delete_body_type(conn: AsyncConnection, code: str, op: Operation) -> None:
    """Delete a body type, unless position types or bodies still use it."""
    await coded.remove(conn, body_type_table, code, op)
    await bump_world(conn)


async def get_position_type(conn: AsyncConnection, code: str) -> PositionType:
    return PositionType(**await coded.fetch(conn, position_type_table, code))


async def list_position_types(
    conn: AsyncConnection,
    limit: int,
    offset: int,
    rules: list[str] | None = None,
    regimes: list[str] | None = None,
) -> tuple[list[PositionType], int]:
    """List position types, optionally only those linked by the given rules or regimes.

    Several values of one filter widen the match; the two filters together narrow it.
    """
    link = position_type_rule_table
    code = position_type_table.c.code
    conditions: list[ColumnElement[bool]] = []
    if rules:
        linked = select(link.c.position_type_code).where(link.c.rule_code.in_(rules))
        conditions.append(code.in_(linked))
    if regimes:
        linked = (
            select(link.c.position_type_code)
            .join(rule_table, rule_table.c.code == link.c.rule_code)
            .where(rule_table.c.regime_code.in_(regimes))
        )
        conditions.append(code.in_(linked))
    rows, total = await coded.fetch_page(
        conn, position_type_table, conditions, limit, offset
    )
    return [PositionType(**row) for row in rows], total


async def write_position_type(
    conn: AsyncConnection, code: str, data: PositionTypeWrite, op: Operation
) -> tuple[PositionType, bool]:
    """Create a position type or change the fields the write gives."""
    creating = not await coded.exists(conn, position_type_table, code)
    columns = data.given(creating)
    await coded.check_codes(conn, columns, {"body_type_code": body_type_table})
    row, created = await coded.upsert(conn, position_type_table, code, columns, op)
    await index_position_type(conn, code)
    await bump_world(conn)
    return PositionType(**row), created


async def reconcile_position_types(
    conn: AsyncConnection, query: CodedReconcileQuery
) -> tuple[list[PositionTypeHit], int]:
    """Rank position types against the query; returns one page of hits and the total."""
    rows, scores, total = await reconcile_coded_rows(conn, position_type_table, query)
    hits = [PositionTypeHit(**row, score=scores[row["code"]]) for row in rows]
    return hits, total


async def delete_position_type(conn: AsyncConnection, code: str, op: Operation) -> None:
    """Delete a position type, unless a rule still links it."""
    await coded.remove(conn, position_type_table, code, op)
    await bump_world(conn)
