"""Regimes and rules: reading, writing and deleting them by code."""

from collections import defaultdict
from collections.abc import Sequence

from sqlalchemy import ColumnElement, delete, func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncConnection

from cadre.exc import InvalidWrite, NotFound
from cadre.logic import coded
from cadre.logic.operation import Operation
from cadre.logic.record import resolve_refs
from cadre.logic.world import bump_world
from cadre.model import (
    Regime,
    Rule,
    position_type_rule_table,
    position_type_table,
    regime_table,
    rule_table,
    territory_table,
)
from cadre.shapes.regime import RegimeWrite, RuleLink, RuleRead, RuleWrite


async def get_regime(conn: AsyncConnection, code: str) -> Regime:
    return Regime(**await coded.fetch(conn, regime_table, code))


async def list_regimes(
    conn: AsyncConnection, limit: int, offset: int
) -> tuple[list[Regime], int]:
    rows, total = await coded.fetch_page(conn, regime_table, [], limit, offset)
    return [Regime(**row) for row in rows], total


async def write_regime(
    conn: AsyncConnection, code: str, data: RegimeWrite, op: Operation
) -> tuple[Regime, bool]:
    """Create a regime or change the fields the write gives."""
    creating = not await coded.exists(conn, regime_table, code)
    columns = data.given(creating)
    refs = {"issuer": (territory_table.name, "issuer_id")}
    await resolve_refs(conn, columns, refs)
    row, created = await coded.upsert(conn, regime_table, code, columns, op)
    await bump_world(conn)
    return Regime(**row), created


async def delete_regime(conn: AsyncConnection, code: str, op: Operation) -> None:
    """Delete a regime, unless it still has rules."""
    await coded.remove(conn, regime_table, code, op)
    await bump_world(conn)


async def get_rule(conn: AsyncConnection, code: str) -> Rule:
    return Rule(**await coded.fetch(conn, rule_table, code))


async def list_rules(
    conn: AsyncConnection, limit: int, offset: int, regimes: list[str] | None = None
) -> tuple[list[Rule], int]:
    """List rules, optionally only those of the given regimes."""
    conditions: list[ColumnElement[bool]] = []
    if regimes:
        conditions.append(rule_table.c.regime_code.in_(regimes))
    rows, total = await coded.fetch_page(conn, rule_table, conditions, limit, offset)
    return [Rule(**row) for row in rows], total


async def write_rule(
    conn: AsyncConnection, code: str, data: RuleWrite, op: Operation
) -> tuple[Rule, bool]:
    """Create a rule or change the fields the write gives.

    Position types, when given, replace the rule's links as a whole.
    """
    creating = not await coded.exists(conn, rule_table, code)
    columns = data.given(creating)
    await coded.check_codes(conn, columns, {"regime_code": regime_table})
    replace_links = creating or "position_types" in data.model_fields_set
    wanted = {link.type: link.note for link in data.position_types or []}
    changed = False
    if replace_links:
        await check_links(conn, data.position_types or [])
        changed = await stored_links(conn, code) != wanted
    row, created = await coded.upsert(conn, rule_table, code, columns, op, changed)
    if replace_links:
        await replace_rule_links(conn, code, wanted)
    await bump_world(conn)
    return Rule(**row), created


async def check_links(conn: AsyncConnection, links: list[RuleLink]) -> None:
    seen: set[str] = set()
    for i, link in enumerate(links):
        loc = ("body", "position_types", i, "type")
        if link.type in seen:
            raise InvalidWrite(f"Position type {link.type!r} is linked twice", loc=loc)
        seen.add(link.type)
        if not await coded.exists(conn, position_type_table, link.type):
            raise NotFound(f"No position type with code {link.type!r}", loc=loc)


async def stored_links(conn: AsyncConnection, code: str) -> dict[str, str | None]:
    links = position_type_rule_table
    stmt = select(links.c.position_type_code, links.c.note).where(
        links.c.rule_code == code
    )
    return {row.position_type_code: row.note for row in await conn.execute(stmt)}


async def replace_rule_links(
    conn: AsyncConnection, code: str, wanted: dict[str, str | None]
) -> None:
    """Make the rule link exactly these position types; kept links keep created_at."""
    links = position_type_rule_table
    unlinked = delete(links).where(
        links.c.rule_code == code, links.c.position_type_code.notin_(wanted)
    )
    await conn.execute(unlinked)
    if wanted:
        values = [
            {"rule_code": code, "position_type_code": type_, "note": note}
            for type_, note in wanted.items()
        ]
        upsert_links = pg_insert(links).values(values)
        upsert_links = upsert_links.on_conflict_do_update(
            index_elements=[links.c.position_type_code, links.c.rule_code],
            set_={"note": upsert_links.excluded.note, "updated_at": func.now()},
        )
        await conn.execute(upsert_links)


async def delete_rule(conn: AsyncConnection, code: str, op: Operation) -> None:
    """Delete a rule; its links go with it."""
    await coded.remove(conn, rule_table, code, op)
    await bump_world(conn)


async def read_rules(conn: AsyncConnection, rules: Sequence[Rule]) -> list[RuleRead]:
    """Build read shapes for several rules with one query for their links."""
    links = position_type_rule_table
    by_rule: dict[str, list[RuleLink]] = defaultdict(list)
    if rules:
        stmt = (
            select(links)
            .where(links.c.rule_code.in_([r.code for r in rules]))
            .order_by(links.c.position_type_code)
        )
        for row in await conn.execute(stmt):
            link = RuleLink(type=row.position_type_code, note=row.note)
            by_rule[row.rule_code].append(link)
    return [RuleRead(**r.model_dump(), position_types=by_rule[r.code]) for r in rules]


async def read_rule(conn: AsyncConnection, rule: Rule) -> RuleRead:
    return (await read_rules(conn, [rule]))[0]
