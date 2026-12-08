from datetime import UTC, datetime

import pytest
from sqlalchemy.ext.asyncio import AsyncConnection

from cadre.logic.exposure import rule_covers, rules_for_position
from cadre.logic.regime import write_rule
from cadre.logic.territory import get_territory_by_key, write_territory
from cadre.model import Level, Rule, Scope, Status, Territory
from cadre.shapes.common import RecordRef
from cadre.shapes.regime import RuleLink, RuleWrite
from cadre.shapes.territory import TerritoryWrite

STAMP = datetime(2026, 1, 1, tzinfo=UTC)
EU, DE, BERLIN, FR, UN = 1, 2, 3, 4, 5


def territory(id: int, level: Level, population: int | None = None) -> Territory:
    return Territory(
        id=id,
        code=None,
        label=str(id),
        level=level,
        is_country=False,
        parent_id=None,
        status=Status.active,
        population=population,
        created_at=STAMP,
        updated_at=STAMP,
        changed_at=STAMP,
    )


def rule(levels: list[Level], scope: Scope, min_population: int | None = None) -> Rule:
    return Rule(
        code="R",
        regime_code="X",
        label="R",
        citation=None,
        quote=None,
        levels=levels,
        min_population=min_population,
        after_office_minimum=None,
        max_retention=None,
        scope=scope,
        created_at=STAMP,
        updated_at=STAMP,
        changed_at=STAMP,
    )


GERMANY = [territory(DE, Level.national), territory(EU, Level.supranational)]
BIG_CITY = [territory(BERLIN, Level.municipal, 3_500_000), *GERMANY]
TOWN = [territory(BERLIN, Level.municipal, 20_000), *GERMANY]
UNCOUNTED = [territory(BERLIN, Level.municipal), *GERMANY]
FRANCE = [territory(FR, Level.national)]
IO = [territory(UN, Level.international)]


@pytest.mark.parametrize(
    ("rule", "issuer", "chain", "covers"),
    [
        (rule([Level.national], Scope.any), EU, GERMANY, True),
        (rule([Level.regional], Scope.any), EU, GERMANY, False),
        (rule([Level.municipal], Scope.any, 1_000_000), EU, BIG_CITY, True),
        (rule([Level.municipal], Scope.any, 1_000_000), EU, TOWN, False),
        (rule([Level.municipal], Scope.any, 1_000_000), EU, UNCOUNTED, False),
        (rule([Level.municipal], Scope.any), EU, UNCOUNTED, True),
        (rule([Level.national], Scope.domestic), EU, GERMANY, True),
        (rule([Level.national], Scope.domestic), DE, GERMANY, True),
        (rule([Level.national], Scope.domestic), EU, FRANCE, False),
        (rule([Level.national], Scope.foreign), EU, FRANCE, True),
        (rule([Level.national], Scope.foreign), EU, GERMANY, False),
        (rule([Level.international], Scope.io), EU, IO, True),
        (rule([Level.national], Scope.io), EU, GERMANY, False),
    ],
    ids=[
        "level listed",
        "level not listed",
        "population reached",
        "population below",
        "population unknown fails a minimum",
        "no minimum ignores population",
        "domestic within the issuer",
        "domestic is the issuer",
        "domestic outside",
        "foreign outside",
        "foreign within",
        "io by level",
        "io is not national",
    ],
)
def test_a_rule_covers_a_territory_by_level_population_and_scope(
    rule: Rule, issuer: int, chain: list[Territory], covers: bool
) -> None:
    assert rule_covers(rule, issuer, chain) is covers


@pytest.mark.asyncio
async def test_rules_for_position_follow_the_links_and_the_territory(
    conn: AsyncConnection, seeded: None
) -> None:
    eu = RecordRef(namespace="rigour", key="eu")
    de = TerritoryWrite(code="de", label="Germany", level=Level.national, parent=eu)
    await write_territory(conn, "rigour", "de", de)
    fr = TerritoryWrite(code="fr", label="France", level=Level.national)
    await write_territory(conn, "rigour", "fr", fr)
    de_id = (await get_territory_by_key(conn, "rigour", "de")).id
    fr_id = (await get_territory_by_key(conn, "rigour", "fr")).id

    async def codes(type_code: str | None, territory_id: int) -> list[str]:
        rules = await rules_for_position(conn, type_code, territory_id)
        return [r.code for r in rules]

    assert await codes(None, de_id) == []
    assert await codes("head_of_state", de_id) == ["A-1"]
    assert await codes("government.head", de_id) == ["A-1", "A-2"]
    assert await codes("government.minister", de_id) == ["A-2", "B-1"]
    assert await codes("government.minister", fr_id) == []

    abroad = RuleWrite(
        regime_code="B",
        label="B-2",
        levels=[Level.national],
        scope=Scope.foreign,
        position_types=[RuleLink(type="government.minister")],
    )
    await write_rule(conn, "B-2", abroad)
    assert await codes("government.minister", fr_id) == ["B-2"]
    assert await codes("government.minister", de_id) == ["A-2", "B-1"]
