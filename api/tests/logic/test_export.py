from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from typing import Any

import pytest
import pytest_asyncio
from followthemoney.statement import Statement
from sqlalchemy.ext.asyncio import AsyncConnection

from cadre.logic.export import (
    PERSON,
    canonical_id,
    export_statements,
    fact_statements,
)
from cadre.logic.operation import Operation
from cadre.logic.person import write_person
from cadre.logic.position import write_position
from cadre.logic.regime import write_rule
from cadre.logic.removal import restrict_person, suppress_person
from cadre.logic.tenure import write_tenure
from cadre.logic.territory import write_territory
from cadre.model import Fact, Level, Person, Rank, Scope
from cadre.shapes.common import RecordRef
from cadre.shapes.fact import FactWrite
from cadre.shapes.person import PersonWrite
from cadre.shapes.position import PositionWrite
from cadre.shapes.regime import RuleLink, RuleWrite
from cadre.shapes.tenure import TenureWrite
from cadre.shapes.territory import TerritoryWrite

CREATED = datetime(2020, 1, 1, tzinfo=UTC)
NOW = datetime(2020, 5, 10, 12, tzinfo=UTC)
# The minister's tenure ends on 2020-05-03; rule A-3 holds it for ten days more.
EXPOSED_ON = datetime(2020, 5, 1, tzinfo=UTC)
RETAINED_ON = NOW
LAPSED_ON = datetime(2020, 6, 1, tzinfo=UTC)
Decide = Callable[[AsyncConnection, int, Operation], Awaitable[Any]]


def fact(prop: str, value: str, id: int = 1, **support: Any) -> Fact:
    values: dict[str, Any] = {
        "original_value": None,
        "lang": None,
        "source_url": None,
        "origin": None,
        "rank": Rank.unsourced,
        "created_at": CREATED,
        **support,
    }
    return Fact(
        id=id,
        resource="person",
        namespace="test",
        key="1",
        property=prop,
        value=value,
        author=1,
        checked_at=None,
        checked_by=None,
        updated_at=values["created_at"],
        deleted_at=None,
        **values,
    )


def claims(stmts: list[Statement]) -> set[tuple[str, str, str | None]]:
    return {(s.prop, s.value, s.lang) for s in stmts}


def statements(facts: list[Fact]) -> list[Statement]:
    return fact_statements(PERSON, "ep-person-1", "ep-person-1", facts, CREATED, NOW)


@pytest.mark.parametrize(
    ("facts", "canonical"),
    [
        ([fact("wikidataId", "Q1")], "Q1"),
        ([fact("wikidataId", "Q1"), fact("wikidataId", "Q1", id=2)], "Q1"),
        ([fact("wikidataId", "Q1"), fact("wikidataId", "Q2", id=2)], "ep-person-1"),
        (
            [
                fact("wikidataId", "Q1"),
                fact("wikidataId", "Q2", id=2, rank=Rank.deprecated),
            ],
            "Q1",
        ),
        ([], "ep-person-1"),
    ],
    ids=["one", "one from two facts", "two", "one deprecated", "none"],
)
def test_the_canonical_id_is_a_single_wikidata_id(
    facts: list[Fact], canonical: str
) -> None:
    assert canonical_id(PERSON, "ep-person-1", facts) == canonical


def test_a_deprecated_value_blocks_every_fact_with_it_whatever_its_lang() -> None:
    facts = [
        fact("name", "Olaf", lang="deu"),
        fact("name", "Olaf", id=2, rank=Rank.deprecated),
        fact("name", "Scholz", id=3),
    ]
    assert claims(statements(facts)) == {("name", "Scholz", None)}


def test_a_date_contained_in_a_finer_one_is_dropped() -> None:
    facts = [
        fact("birthDate", "1980"),
        fact("birthDate", "1980-05-01", id=2),
        fact("birthDate", "1979", id=3),
    ]
    assert claims(statements(facts)) == {
        ("birthDate", "1980-05-01", None),
        ("birthDate", "1979", None),
    }


def test_one_statement_takes_the_longest_support_and_earliest_first_seen() -> None:
    early = datetime(2019, 1, 1, tzinfo=UTC)
    facts = [
        fact("name", "Olaf", origin="ai", original_value="olaf"),
        fact("name", "Olaf", id=2, origin="crawl", created_at=early),
        fact("name", "Olaf", id=3, original_value="  Olaf  "),
        fact("name", "Olaf", id=4, source_url="https://example.org/"),
    ]
    stmts = {s.prop: s for s in statements(facts)}
    assert set(stmts) == {"name", "sourceUrl"}
    name = stmts["name"]
    assert (name.origin, name.original_value) == ("crawl", "  Olaf  ")
    assert (name.first_seen, name.last_seen) == (
        "2019-01-01T00:00:00",
        "2020-05-10T12:00:00",
    )
    assert stmts["sourceUrl"].value == "https://example.org/"
    assert stmts["sourceUrl"].first_seen == "2020-01-01T00:00:00"


def ref(namespace: str, key: str) -> RecordRef:
    return RecordRef(namespace=namespace, key=key)


async def add_person(
    conn: AsyncConnection, op: Operation, key: str, **props: str
) -> Person:
    facts = {prop: [FactWrite(value=value)] for prop, value in props.items()}
    person, _ = await write_person(conn, "wikidata", key, PersonWrite(facts=facts), op)
    return person


async def hold(
    conn: AsyncConnection, op: Operation, key: str, person: str, position: str
) -> None:
    held = TenureWrite(
        person=ref("wikidata", person),
        position=ref("wikidata", position),
        facts={"endDate": [FactWrite(value="2020-05-03")]},
    )
    await write_tenure(conn, "test", key, held, op)


@pytest_asyncio.fixture
async def minister(conn: AsyncConnection, seeded: None, op: Operation) -> Person:
    """A junior minister, whose one tenure ended on 2020-05-03, under rule A-3 only."""
    de = TerritoryWrite(code="de", label="Germany", level=Level.national)
    await write_territory(conn, "rigour", "de", de, op)
    kept = RuleWrite(
        regime_code="A",
        label="A-3",
        levels=[Level.national],
        scope=Scope.domestic,
        after_office_minimum=0,
        max_retention=10,
        position_types=[RuleLink(type="government.junior")],
    )
    await write_rule(conn, "A-3", kept, op)
    position = PositionWrite(
        label="Junior minister",
        territory=ref("rigour", "de"),
        position_type_code="government.junior",
        facts={"wikidataId": [FactWrite(value="Q1")]},
    )
    await write_position(conn, "wikidata", "Q1", position, op)
    person = await add_person(conn, op, "Q10", name="Olaf Scholz", wikidataId="Q10")
    await hold(conn, op, "T1", "Q10", "Q1")
    await conn.commit()
    return person


async def export(conn: AsyncConnection, now: datetime) -> list[Statement]:
    return [stmt async for stmt in export_statements(conn, now)]


def entities(stmts: list[Statement]) -> set[str]:
    return {s.entity_id for s in stmts}


@pytest.mark.parametrize(
    ("now", "unbounded", "death", "decide", "exported"),
    [
        (EXPOSED_ON, False, None, None, True),
        (RETAINED_ON, False, None, None, True),
        (LAPSED_ON, False, None, None, False),
        (LAPSED_ON, True, None, None, False),
        (EXPOSED_ON, False, "2000", None, False),
        (EXPOSED_ON, False, None, restrict_person, False),
        (EXPOSED_ON, False, None, suppress_person, False),
    ],
    ids=[
        "exposed",
        "retained",
        "lapsed",
        "lapsed with a window retained forever",
        "discarded",
        "restricted",
        "suppressed",
    ],
)
@pytest.mark.asyncio
async def test_a_person_is_exported_while_a_regime_holds_them_retained_and_not_withheld(
    conn: AsyncConnection,
    minister: Person,
    op: Operation,
    now: datetime,
    unbounded: bool,
    death: str | None,
    decide: Decide | None,
    exported: bool,
) -> None:
    if unbounded:
        forever = RuleWrite(
            regime_code="B",
            label="B-2",
            levels=[Level.national],
            scope=Scope.domestic,
            after_office_minimum=0,
            position_types=[RuleLink(type="government.junior")],
        )
        await write_rule(conn, "B-2", forever, op)
    if death is not None:
        await add_person(conn, op, "Q10", deathDate=death)
    if decide is not None:
        await decide(conn, minister.id, op)
    stmts = await export(conn, now)
    assert (f"ep-person-{minister.id}" in entities(stmts)) is exported
    assert bool(stmts) is exported


@pytest.mark.asyncio
async def test_an_exported_person_takes_every_live_tenure_and_its_position(
    conn: AsyncConnection, minister: Person, op: Operation
) -> None:
    unaligned = PositionWrite(label="Party chair", territory=ref("rigour", "de"))
    party, _ = await write_position(conn, "wikidata", "Q2", unaligned, op)
    await hold(conn, op, "T2", "Q10", "Q2")
    stmts = await export(conn, RETAINED_ON)
    occupancies = {s.entity_id for s in stmts if s.schema == "Occupancy"}
    assert len(occupancies) == 2
    posts = {s.value for s in stmts if s.prop == "post"}
    positions = {s.canonical_id for s in stmts if s.schema == "Position"}
    assert posts == positions == {"Q1", f"ep-position-{party.id}"}


@pytest.mark.asyncio
async def test_the_export_generates_the_pep_statements(
    conn: AsyncConnection, minister: Person
) -> None:
    stmts = await export(conn, RETAINED_ON)
    by_schema: dict[str, set[tuple[str, str]]] = {}
    for stmt in stmts:
        by_schema.setdefault(stmt.schema, set()).add((stmt.prop, stmt.value))
    assert {s.canonical_id for s in stmts if s.schema == "Person"} == {"Q10"}
    assert {s.canonical_id for s in stmts if s.schema == "Position"} == {"Q1"}
    assert {
        ("topics", "role.pep"),
        ("pepRegimeId", "A"),
        ("name", "Olaf Scholz"),
        ("wikidataId", "Q10"),
    } <= by_schema["Person"]
    assert len([s for s in stmts if s.schema == "Person" and s.prop == "name"]) == 1
    assert {
        ("holder", "Q10"),
        ("post", "Q1"),
        ("status", "ended"),
        ("pepRuleId", "A-3"),
        ("endDate", "2020-05-03"),
    } <= by_schema["Occupancy"]
    assert {
        ("topics", "gov.national"),
        ("pepRuleId", "A-3"),
        ("name", "Junior minister"),
        ("country", "de"),
    } <= by_schema["Position"]


@pytest.mark.asyncio
async def test_a_position_held_by_several_persons_goes_out_once(
    conn: AsyncConnection, minister: Person, op: Operation
) -> None:
    await add_person(conn, op, "Q11", name="Christian Lindner")
    await hold(conn, op, "T2", "Q11", "Q1")
    stmts = await export(conn, RETAINED_ON)
    names = [s for s in stmts if s.schema == "Position" and s.prop == "name"]
    assert len(names) == 1
    assert len({s.entity_id for s in stmts if s.schema == "Occupancy"}) == 2
