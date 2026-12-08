"""Exposure: which rules apply to a position.

The first of the exposure questions of `docs/exposure.md`; the rest follow. The
answers depend on the policy side only, so they are cached by world version.
"""

from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncConnection

from cadre.logic.territory import territory_chain
from cadre.logic.world import cached_by_world
from cadre.model import (
    Level,
    Rule,
    Scope,
    Territory,
    position_type_rule_table,
    regime_table,
    rule_table,
)

IO_LEVELS = frozenset({Level.international, Level.supranational})


@cached_by_world
async def chain_of(conn: AsyncConnection, territory_id: int) -> list[Territory]:
    """Return a territory and its ancestors, nearest first, cached by world version."""
    return await territory_chain(conn, territory_id)


def scope_holds(scope: Scope, issuer_id: int, chain: Sequence[Territory]) -> bool:
    """Tell whether a territory, given as its chain, is in a rule's scope.

    Domestic means the issuer entrusts the function: the territory is the issuer or
    lies within it at any depth. Foreign is any other territory. An international
    organisation is told by the territory's level, not its chain.
    """
    match scope:
        case Scope.domestic:
            return any(t.id == issuer_id for t in chain)
        case Scope.foreign:
            return all(t.id != issuer_id for t in chain)
        case Scope.io:
            return chain[0].level in IO_LEVELS
        case Scope.any:
            return True


def rule_covers(rule: Rule, issuer_id: int, chain: Sequence[Territory]) -> bool:
    """Tell whether a rule applies at a territory, given as its chain.

    The territory's level must be one the rule lists, its population must reach the
    rule's minimum when one is set (an unknown population does not), and the
    rule's scope must hold against the regime's issuer.
    """
    territory = chain[0]
    if territory.level not in rule.levels:
        return False
    if rule.min_population is not None and (
        territory.population is None or territory.population < rule.min_population
    ):
        return False
    return scope_holds(rule.scope, issuer_id, chain)


@cached_by_world
async def rules_for_position(
    conn: AsyncConnection, position_type_code: str | None, territory_id: int
) -> list[Rule]:
    """Return the rules that apply to a position of this type in this territory.

    An unaligned position has none. Many positions share few (type, territory)
    pairs, so the answer is cached by world version.
    """
    if position_type_code is None:
        return []
    chain = await chain_of(conn, territory_id)
    links = position_type_rule_table
    stmt = (
        select(rule_table, regime_table.c.issuer_id)
        .join(links, links.c.rule_code == rule_table.c.code)
        .join(regime_table, regime_table.c.code == rule_table.c.regime_code)
        .where(links.c.position_type_code == position_type_code)
        .order_by(rule_table.c.code)
    )
    rules: list[Rule] = []
    for row in await conn.execute(stmt):
        values = dict(row._mapping)
        issuer_id = values.pop("issuer_id")
        rule = Rule(**values)
        if rule_covers(rule, issuer_id, chain):
            rules.append(rule)
    return rules
