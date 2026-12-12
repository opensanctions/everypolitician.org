import pytest
from sqlalchemy.ext.asyncio import AsyncConnection

from cadre.exc import CadreError, InvalidWrite, NotFound
from cadre.logic.operation import Operation
from cadre.logic.regime import (
    delete_regime,
    delete_rule,
    get_regime,
    get_rule,
    list_regimes,
    list_rules,
    read_rule,
    write_regime,
    write_rule,
)
from cadre.logic.territory import get_territory_by_key
from cadre.model import Level, Scope
from cadre.shapes.common import RecordRef
from cadre.shapes.regime import RegimeWrite, RuleLink, RuleWrite


def rule(regime: str = "A", *types: str, note: str | None = None) -> RuleWrite:
    return RuleWrite(
        regime_code=regime,
        label="Ministers",
        levels=[Level.national, Level.regional],
        after_office_minimum=365,
        scope=Scope.foreign,
        position_types=[RuleLink(type=t, note=note) for t in types],
    )


@pytest.mark.asyncio
async def test_regime_issuer_is_a_territory_record(
    conn: AsyncConnection,
    seeded: None,
    op: Operation,
) -> None:
    eu = await get_territory_by_key(conn, "rigour", "eu")
    data = RegimeWrite(label="AMLR", issuer=RecordRef(namespace="rigour", key="eu"))
    regime, created = await write_regime(conn, "EU-AMLR", data, op)
    assert created and regime.issuer_id == eu.id
    assert await get_regime(conn, "EU-AMLR") == regime
    assert (await list_regimes(conn, 10, 0))[1] == 3

    data.issuer = RecordRef(namespace="rigour", key="xx")
    with pytest.raises(NotFound) as exc:
        await write_regime(conn, "EU-AMLR", data, op)
    assert exc.value.loc == ("body", "issuer")


@pytest.mark.asyncio
async def test_rule_write_replaces_its_links(
    conn: AsyncConnection,
    seeded: None,
    op: Operation,
) -> None:
    created_rule, created = await write_rule(
        conn, "A-3", rule("A", "head_of_state", "government.head", note="Heads"), op
    )
    assert created
    assert created_rule.levels == [Level.national, Level.regional]
    read = await read_rule(conn, created_rule)
    assert read.position_types == [
        RuleLink(type="government.head", note="Heads"),
        RuleLink(type="head_of_state", note="Heads"),
    ]
    updated, created = await write_rule(conn, "A-3", rule("B", "government.junior"), op)
    assert not created and updated.regime_code == "B"
    read = await read_rule(conn, await get_rule(conn, "A-3"))
    assert read.position_types == [RuleLink(type="government.junior")]


@pytest.mark.asyncio
async def test_rule_changes_with_its_links_and_keeps_them_when_not_given(
    conn: AsyncConnection,
    seeded: None,
    op: Operation,
) -> None:
    first, _ = await write_rule(conn, "A-3", rule("A", "head_of_state"), op)
    await conn.commit()
    same, _ = await write_rule(conn, "A-3", rule("A", "head_of_state"), op)
    await conn.commit()
    assert same.changed_at == first.changed_at
    noted, _ = await write_rule(conn, "A-3", rule("A", "head_of_state", note="x"), op)
    await conn.commit()
    assert noted.changed_at > same.changed_at
    relinked, _ = await write_rule(conn, "A-3", rule("A", "government.head"), op)
    assert relinked.changed_at > noted.changed_at
    relabeled, _ = await write_rule(conn, "A-3", RuleWrite(label="Heads"), op)
    read = await read_rule(conn, relabeled)
    assert [link.type for link in read.position_types] == ["government.head"]
    assert read.label == "Heads" and read.scope == Scope.foreign


@pytest.mark.parametrize(
    ("data", "error", "loc"),
    [
        (rule("X"), NotFound, ("body", "regime_code")),
        (rule("A", "nothing"), NotFound, ("body", "position_types", 0, "type")),
        (
            rule("A", "head_of_state", "head_of_state"),
            InvalidWrite,
            ("body", "position_types", 1, "type"),
        ),
    ],
    ids=["unknown regime", "unknown position type", "position type twice"],
)
@pytest.mark.asyncio
async def test_rule_write_checks_its_references(
    conn: AsyncConnection,
    seeded: None,
    data: RuleWrite,
    error: type[CadreError],
    loc: tuple[str | int, ...],
    op: Operation,
) -> None:
    with pytest.raises(error) as exc:
        await write_rule(conn, "A-3", data, op)
    assert exc.value.loc == loc


@pytest.mark.asyncio
async def test_regime_delete_waits_for_its_rules(
    conn: AsyncConnection,
    seeded: None,
    op: Operation,
) -> None:
    with pytest.raises(InvalidWrite):
        await delete_regime(conn, "B", op)
    await delete_rule(conn, "B-1", op)
    await delete_regime(conn, "B", op)
    with pytest.raises(NotFound):
        await get_regime(conn, "B")
    with pytest.raises(NotFound):
        await delete_rule(conn, "B-1", op)


@pytest.mark.parametrize(
    ("regimes", "expected"),
    [
        (None, ["A-1", "A-2", "B-1"]),
        (["A"], ["A-1", "A-2"]),
        (["A", "B"], ["A-1", "A-2", "B-1"]),
        (["X"], []),
    ],
)
@pytest.mark.asyncio
async def test_list_rules_filters_by_regime(
    conn: AsyncConnection,
    seeded: None,
    regimes: list[str] | None,
    expected: list[str],
) -> None:
    results, total = await list_rules(conn, 10, 0, regimes=regimes)
    assert [r.code for r in results] == expected
    assert total == len(expected)
