"""Body types and position types: reading, writing and deleting them by code."""

from sqlalchemy import ColumnElement, select
from sqlalchemy.ext.asyncio import AsyncConnection

from cadre.exc import InvalidWrite, NotFound
from cadre.logic import coded
from cadre.model import (
    BodyType,
    PositionType,
    body_table,
    body_type_table,
    position_type_rule_table,
    position_type_table,
    rule_table,
)
from cadre.shapes.types import BodyTypeWrite, PositionTypeWrite


async def get_body_type(conn: AsyncConnection, code: str) -> BodyType:
    return BodyType(**await coded.fetch(conn, body_type_table, code))


async def list_body_types(
    conn: AsyncConnection, limit: int, offset: int
) -> tuple[list[BodyType], int]:
    rows, total = await coded.fetch_page(conn, body_type_table, [], limit, offset)
    return [BodyType(**row) for row in rows], total


async def write_body_type(
    conn: AsyncConnection, code: str, data: BodyTypeWrite
) -> tuple[BodyType, bool]:
    """Create or replace a body type; returns it and whether it was created."""
    row, created = await coded.upsert(conn, body_type_table, code, data.model_dump())
    return BodyType(**row), created


async def delete_body_type(conn: AsyncConnection, code: str) -> None:
    """Delete a body type, unless position types or bodies still use it."""
    stmt = select(position_type_table.c.code).where(
        position_type_table.c.body_type_code == code
    )
    if (user := await conn.scalar(stmt.limit(1))) is not None:
        msg = f"Body type {code!r} is used by position type {user!r}"
        raise InvalidWrite(msg)
    body_stmt = select(body_table.c.id).where(body_table.c.body_type_code == code)
    if (body_id := await conn.scalar(body_stmt.limit(1))) is not None:
        raise InvalidWrite(f"Body type {code!r} is used by body {body_id}")
    await coded.remove(conn, body_type_table, code)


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
    conn: AsyncConnection, code: str, data: PositionTypeWrite
) -> tuple[PositionType, bool]:
    """Create or replace a position type; returns it and whether it was created."""
    body_type = data.body_type_code
    if body_type is not None and not await coded.exists(
        conn, body_type_table, body_type
    ):
        msg = f"No body type with code {body_type!r}"
        raise NotFound(msg, loc=("body", "body_type_code"))
    columns = data.model_dump()
    columns["role"] = data.role.value
    row, created = await coded.upsert(conn, position_type_table, code, columns)
    return PositionType(**row), created


async def delete_position_type(conn: AsyncConnection, code: str) -> None:
    """Delete a position type, unless a rule still links it."""
    link = position_type_rule_table
    stmt = select(link.c.rule_code).where(link.c.position_type_code == code)
    if (rule := await conn.scalar(stmt.limit(1))) is not None:
        raise InvalidWrite(f"Position type {code!r} is linked by rule {rule!r}")
    await coded.remove(conn, position_type_table, code)
