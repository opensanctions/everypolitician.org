from datetime import UTC, date, datetime

import pytest
from sqlalchemy.ext.asyncio import AsyncConnection

from cadre.logic.body import get_body_by_key, write_body
from cadre.logic.exposure import (
    discard_reason,
    fold_regimes,
    person_exposure,
    person_retention,
    position_exposure,
    position_topics,
    rule_covers,
    rules_for_position,
    system_cutoff,
    tenure_exposure,
    tenure_retention,
    tenure_windows,
)
from cadre.logic.operation import Operation
from cadre.logic.person import get_person_by_key, write_person
from cadre.logic.position import get_position_by_key, write_position
from cadre.logic.regime import write_rule
from cadre.logic.tenure import get_tenure_by_key, write_tenure
from cadre.logic.territory import get_territory_by_key, write_territory
from cadre.logic.types import write_body_type, write_position_type
from cadre.model import (
    Account,
    Level,
    Rule,
    Scope,
    Status,
    Tenure,
    TenureStatus,
    Territory,
)
from cadre.shapes.body import BodyWrite
from cadre.shapes.common import RecordRef
from cadre.shapes.exposure import Discard, Retention, RuleWindow, WindowState
from cadre.shapes.fact import FactWrite
from cadre.shapes.person import PersonWrite
from cadre.shapes.position import PositionWrite
from cadre.shapes.regime import RuleLink, RuleWrite
from cadre.shapes.tenure import TenureWrite
from cadre.shapes.territory import TerritoryWrite
from cadre.shapes.types import BodyTypeWrite, PositionTypeWrite

STAMP = datetime(2026, 1, 1, tzinfo=UTC)
EU, DE, BERLIN, FR, US, UN = 1, 2, 3, 4, 5, 6
EXPOSED, RETAINED, LAPSED = WindowState


def territory(
    id: int, level: Level, population: int | None = None, code: str | None = None
) -> Territory:
    return Territory(
        id=id,
        code=code,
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


def rule(
    levels: list[Level] | None = None,
    scope: Scope = Scope.any,
    min_population: int | None = None,
    code: str = "R",
    regime: str = "X",
    minimum: int | None = None,
    retention: int | None = None,
) -> Rule:
    return Rule(
        code=code,
        regime_code=regime,
        label=code,
        citation=None,
        quote=None,
        levels=levels or [Level.national],
        min_population=min_population,
        after_office_minimum=minimum,
        max_retention=retention,
        scope=scope,
        created_at=STAMP,
        updated_at=STAMP,
        changed_at=STAMP,
    )


def tenure(start: str | None = None, ended_on: str | None = None) -> Tenure:
    return Tenure(
        id=1,
        person_namespace="wikidata",
        person_key="Q1",
        position_namespace="wikidata",
        position_key="Q2",
        start_date=start,
        end_date=None,
        term_start=None,
        term_end=None,
        declaration_date=None,
        ended_on=ended_on,
        status=TenureStatus.unknown,
        created_at=STAMP,
        updated_at=STAMP,
        changed_at=STAMP,
    )


def day(value: str | None) -> date | None:
    return None if value is None else date.fromisoformat(value)


def window(
    regime: str,
    state: WindowState,
    exposed_until: date | None = None,
    retained_until: date | None = None,
) -> RuleWindow:
    return RuleWindow(
        rule=f"{regime}-1",
        regime=regime,
        state=state,
        exposed_until=exposed_until,
        retained_until=retained_until,
    )


EU_ISSUER = territory(EU, Level.supranational, code="eu")
DE_ISSUER = territory(DE, Level.national, code="de")
GERMANY = [territory(DE, Level.national, code="de"), EU_ISSUER]
BIG_CITY = [territory(BERLIN, Level.municipal, 3_500_000), *GERMANY]
TOWN = [territory(BERLIN, Level.municipal, 20_000), *GERMANY]
UNCOUNTED = [territory(BERLIN, Level.municipal), *GERMANY]
FRANCE = [territory(FR, Level.national, code="fr")]
AMERICA = [territory(US, Level.national, code="us")]
IO = [territory(UN, Level.international)]


@pytest.mark.parametrize(
    ("rule", "issuer", "chain", "covers"),
    [
        (rule([Level.national]), EU_ISSUER, GERMANY, True),
        (rule([Level.regional]), EU_ISSUER, GERMANY, False),
        (rule([Level.municipal], min_population=1_000_000), EU_ISSUER, BIG_CITY, True),
        (rule([Level.municipal], min_population=1_000_000), EU_ISSUER, TOWN, False),
        (
            rule([Level.municipal], min_population=1_000_000),
            EU_ISSUER,
            UNCOUNTED,
            False,
        ),
        (rule([Level.municipal]), EU_ISSUER, UNCOUNTED, True),
        (rule(scope=Scope.domestic), EU_ISSUER, GERMANY, True),
        (rule(scope=Scope.domestic), DE_ISSUER, GERMANY, True),
        (rule(scope=Scope.domestic), EU_ISSUER, FRANCE, True),
        (rule(scope=Scope.domestic), EU_ISSUER, AMERICA, False),
        (rule(scope=Scope.foreign), EU_ISSUER, AMERICA, True),
        (rule(scope=Scope.foreign), EU_ISSUER, GERMANY, False),
        (rule(scope=Scope.foreign), EU_ISSUER, FRANCE, False),
        (rule([Level.international], Scope.io), EU_ISSUER, IO, True),
        (rule(scope=Scope.io), EU_ISSUER, GERMANY, False),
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
        "domestic by membership",
        "domestic outside",
        "foreign outside",
        "foreign within",
        "foreign excludes a member",
        "io by level",
        "io is not national",
    ],
)
def test_a_rule_covers_a_territory_by_level_population_and_scope(
    rule: Rule, issuer: Territory, chain: list[Territory], covers: bool
) -> None:
    assert rule_covers(rule, issuer, chain) is covers


@pytest.mark.parametrize(
    ("minimum", "retention", "start", "ended_on", "as_of", "expected"),
    [
        (
            0,
            0,
            None,
            "2020-05-03",
            date(2020, 5, 3),
            (EXPOSED, "2020-05-03", "2020-05-03"),
        ),
        (
            0,
            0,
            None,
            "2020-05-03",
            date(2020, 5, 4),
            (LAPSED, "2020-05-03", "2020-05-03"),
        ),
        (
            1826,
            1826,
            None,
            "2020-05-03",
            date(2025, 5, 3),
            (EXPOSED, "2025-05-03", "2025-05-03"),
        ),
        (
            1826,
            1826,
            None,
            "2020-05-03",
            date(2025, 5, 4),
            (LAPSED, "2025-05-03", "2025-05-03"),
        ),
        (
            365,
            None,
            None,
            "2020-05-03",
            date(2021, 5, 3),
            (EXPOSED, "2021-05-03", None),
        ),
        (
            365,
            None,
            None,
            "2020-05-03",
            date(2099, 1, 1),
            (RETAINED, "2021-05-03", None),
        ),
        (None, None, None, "2020-05-03", date(2099, 1, 1), (EXPOSED, None, None)),
        (
            0,
            10,
            None,
            "2020-05-03",
            date(2020, 5, 10),
            (RETAINED, "2020-05-03", "2020-05-13"),
        ),
        (
            0,
            10,
            None,
            "2020-05-03",
            date(2020, 5, 14),
            (LAPSED, "2020-05-03", "2020-05-13"),
        ),
        (0, 0, None, "2020", date(2020, 12, 31), (EXPOSED, "2020-12-31", "2020-12-31")),
        (0, 0, None, "2020", date(2021, 1, 1), (LAPSED, "2020-12-31", "2020-12-31")),
        (0, 0, None, None, date(2099, 1, 1), (EXPOSED, None, None)),
        (0, 0, "2030", None, date(2026, 1, 1), None),
        (0, 0, "2026-01-01", None, date(2026, 1, 1), (EXPOSED, None, None)),
    ],
    ids=[
        "no period holds through the last day",
        "no period lapses the day after",
        "equal periods hold for the period",
        "equal periods lapse after it",
        "a minimum without maximum is exposed",
        "then retained without end",
        "no minimum is exposed without end",
        "a maximum alone retains after office",
        "then lapses",
        "a year holds through its last day",
        "and lapses after it",
        "a held tenure is exposed without end",
        "no window before the start",
        "a start on the day counts",
    ],
)
def test_a_window_is_exposed_then_retained_then_lapsed_by_the_rules_periods(
    minimum: int | None,
    retention: int | None,
    start: str | None,
    ended_on: str | None,
    as_of: date,
    expected: tuple[WindowState, str | None, str | None] | None,
) -> None:
    rules = [rule(minimum=minimum, retention=retention)]
    windows = tenure_windows(rules, tenure(start, ended_on), as_of)
    if expected is None:
        assert windows == []
        return
    state, exposed_until, retained_until = expected
    assert len(windows) == 1
    assert windows[0].state == state
    assert windows[0].exposed_until == day(exposed_until)
    assert windows[0].retained_until == day(retained_until)


NONE = rule(code="A", retention=None)
TEN = rule(code="B", retention=10)
TWENTY = rule(code="C", retention=20)
TWENTY_TOO = rule(code="B2", retention=20)
FLOOR = rule(code="D", minimum=30, retention=None)
FLOOR_OVER_CEILING = rule(code="E", minimum=20, retention=10)
ZERO_FLOOR = rule(code="F", minimum=0, retention=None)


@pytest.mark.parametrize(
    ("rules", "tenure_", "expected"),
    [
        ([NONE], tenure(ended_on="2020-05-03"), None),
        ([NONE, TEN, TWENTY], tenure(ended_on="2020-05-03"), ("C", "2020-05-23")),
        ([TWENTY, TWENTY_TOO], tenure(ended_on="2020-05-03"), ("B2", "2020-05-23")),
        ([FLOOR], tenure(ended_on="2020-05-03"), ("D", "2020-06-02")),
        ([FLOOR_OVER_CEILING], tenure(ended_on="2020-05-03"), ("E", "2020-05-23")),
        (
            [TWENTY, FLOOR_OVER_CEILING],
            tenure(ended_on="2020-05-03"),
            ("C", "2020-05-23"),
        ),
        ([ZERO_FLOOR], tenure(ended_on="2020-05-03"), ("F", "2020-05-03")),
        ([TEN, TWENTY], tenure(), ("C", None)),
        ([TWENTY], tenure(start="2030"), None),
    ],
    ids=[
        "no named period retains nothing",
        "the longest named period",
        "ties go to the lower code",
        "a floor alone retains",
        "the floor when it is longer",
        "the ceiling when it is longer",
        "a zero floor retains through the end",
        "open while held",
        "nothing before the start",
    ],
)
def test_a_tenure_is_retained_by_the_longest_named_period_floor_or_ceiling(
    rules: list[Rule], tenure_: Tenure, expected: tuple[str, str | None] | None
) -> None:
    retention = tenure_retention(rules, tenure_, date(2026, 1, 1))
    if expected is None:
        assert retention is None
    else:
        code, until = expected
        assert retention == Retention(rule=code, until=day(until))


@pytest.mark.parametrize(
    ("birth", "death", "discarded", "cutoff"),
    [
        ("1990", None, None, "2110-12-31"),
        (None, None, None, None),
        ("1900", None, Discard.aged, "2020-12-31"),
        ("1906-12-08", None, Discard.aged, "2026-12-08"),
        ("1906-12-09", None, None, "2026-12-09"),
        ("1900", "2020", None, "2030-12-31"),
        (None, "2016-12-08", Discard.dead, "2026-12-08"),
        (None, "2016-12-09", None, "2026-12-09"),
        ("2010", None, Discard.minor, "2130-12-31"),
        ("2008-12-10", None, Discard.minor, "2128-12-10"),
        ("2008-12-09", None, None, "2128-12-09"),
    ],
    ids=[
        "alive and grown",
        "no dates",
        "born 120 years ago",
        "the day before the limit",
        "the day of the limit",
        "a known death stops the age rule",
        "died over ten years ago",
        "died ten years ago today",
        "a child",
        "the day after 18",
        "18 today",
    ],
)
def test_the_system_rules_discard_by_life_dates(
    birth: str | None, death: str | None, discarded: Discard | None, cutoff: str | None
) -> None:
    as_of = date(2026, 12, 9)
    assert discard_reason(birth, death, as_of) == discarded
    assert system_cutoff(birth, death) == day(cutoff)


def test_a_persons_regimes_fold_its_windows_and_its_retention_spans_its_tenures() -> (
    None
):
    may = date(2020, 5, 13)
    june = date(2020, 6, 13)
    windows = [
        window("A", EXPOSED, None, None),
        window("A", LAPSED, may, may),
        window("B", RETAINED, may, june),
        window("B", RETAINED, may, may),
        window("C", LAPSED, may, may),
    ]
    folded = fold_regimes(windows)
    assert [(f.regime, f.state, f.until) for f in folded] == [
        ("A", EXPOSED, None),
        ("B", RETAINED, june),
    ]

    as_of = date(2020, 6, 1)
    assert person_retention([], None, as_of) == (False, None)
    open_ = Retention(rule="R", until=None)
    ended = Retention(rule="R", until=june)
    past = Retention(rule="R", until=may)
    assert person_retention([open_, ended], None, as_of) == (True, None)
    assert person_retention([ended, past], None, as_of) == (True, june)
    assert person_retention([past], None, as_of) == (False, may)
    assert person_retention([open_], may, as_of) == (False, may)
    assert person_retention([ended], date(2030, 1, 1), as_of) == (True, june)


@pytest.mark.parametrize(
    ("level", "topics"),
    [
        (Level.national, ["gov.executive", "gov.head", "gov.national"]),
        (Level.subregional, ["gov.executive", "gov.head", "gov.state"]),
        (Level.supranational, ["gov.executive", "gov.head", "gov.igo"]),
        (Level.submunicipal, ["gov.executive", "gov.head", "gov.muni"]),
    ],
)
def test_topics_follow_the_type_the_body_and_the_level(
    level: Level, topics: list[str]
) -> None:
    assert position_topics(["gov.head"], ["gov.executive", "gov.head"], level) == topics


def ref(namespace: str, key: str) -> RecordRef:
    return RecordRef(namespace=namespace, key=key)


@pytest.mark.asyncio
async def test_rules_for_position_follow_the_links_and_the_territory(
    conn: AsyncConnection,
    seeded: None,
    op: Operation,
) -> None:
    de = TerritoryWrite(code="de", label="Germany", level=Level.national)
    await write_territory(conn, "rigour", "de", de, op)
    us = TerritoryWrite(code="us", label="United States", level=Level.national)
    await write_territory(conn, "rigour", "us", us, op)
    de_id = (await get_territory_by_key(conn, "rigour", "de")).id
    us_id = (await get_territory_by_key(conn, "rigour", "us")).id

    async def codes(type_code: str | None, territory_id: int) -> list[str]:
        rules = await rules_for_position(conn, type_code, territory_id)
        return [r.code for r in rules]

    assert await codes(None, de_id) == []
    assert await codes("head_of_state", de_id) == ["A-1"]
    assert await codes("government.head", de_id) == ["A-1", "A-2"]
    assert await codes("government.minister", de_id) == ["A-2", "B-1"]
    assert await codes("government.minister", us_id) == []

    abroad = RuleWrite(
        regime_code="B",
        label="B-2",
        levels=[Level.national],
        scope=Scope.foreign,
        position_types=[RuleLink(type="government.minister")],
    )
    await write_rule(conn, "B-2", abroad, op)
    assert await codes("government.minister", us_id) == ["B-2"]
    assert await codes("government.minister", de_id) == ["A-2", "B-1"]


@pytest.mark.asyncio
async def test_person_exposure_reads_live_tenures_and_their_positions(
    conn: AsyncConnection,
    seeded: None,
    account: Account,
    op: Operation,
) -> None:
    de = TerritoryWrite(code="de", label="Germany", level=Level.national)
    await write_territory(conn, "rigour", "de", de, op)
    germany = ref("rigour", "de")
    await write_body_type(
        conn,
        "government",
        BodyTypeWrite(label="Government", topics=["gov.executive"]),
        op,
    )
    await write_position_type(
        conn, "government.head", PositionTypeWrite(topics=["gov.head"]), op
    )
    kept = RuleWrite(
        regime_code="A",
        label="A-3",
        levels=[Level.national],
        scope=Scope.domestic,
        after_office_minimum=0,
        max_retention=10,
        position_types=[RuleLink(type="government.head")],
    )
    await write_rule(conn, "A-3", kept, op)
    await write_body(
        conn,
        "wikidata",
        "Q5",
        BodyWrite(label="Cabinet", territory=germany, body_type_code="government"),
        op,
    )
    positions = [
        (
            "Q1",
            PositionWrite(
                label="Chancellor",
                territory=germany,
                position_type_code="government.head",
            ),
        ),
        (
            "Q2",
            PositionWrite(
                label="Reich Chancellor",
                territory=germany,
                position_type_code="government.head",
                status=Status.historical,
            ),
        ),
        ("Q3", PositionWrite(label="Cabinet member", body=ref("wikidata", "Q5"))),
    ]
    for key, data in positions:
        await write_position(conn, "wikidata", key, data, op)
    person = PersonWrite(label="Olaf", facts={"birthDate": [FactWrite(value="1970")]})
    await write_person(conn, "wikidata", "Q10", person, op)
    tenures = [
        ("T1", "Q1", {"endDate": [FactWrite(value="2020-05-03")]}),
        ("T2", "Q2", {}),
        ("T3", "Q3", {}),
    ]
    for key, position, facts in tenures:
        held = TenureWrite(
            person=ref("wikidata", "Q10"),
            position=ref("wikidata", position),
            facts=facts,
        )
        await write_tenure(conn, "test", key, held, op)

    cabinet = await get_position_by_key(conn, "wikidata", "Q3")
    unaligned = await position_exposure(conn, cabinet)
    assert unaligned.rules == [] and unaligned.regimes == []
    assert unaligned.topics == ["gov.executive", "gov.national"]
    assert (await get_body_by_key(conn, "wikidata", "Q5")).id == cabinet.body_id

    olaf = await get_person_by_key(conn, "wikidata", "Q10")
    answer = await person_exposure(conn, olaf, date(2020, 5, 10))
    assert answer.discarded is None
    assert [(r.regime, r.state, r.until) for r in answer.regimes] == [
        ("A", EXPOSED, None)
    ]
    assert (answer.retained, answer.retained_until) == (True, date(2020, 5, 13))
    by_position = {t.position.position: t for t in answer.tenures}
    chancellor = by_position[(await get_position_by_key(conn, "wikidata", "Q1")).id]
    assert chancellor.position.rules == ["A-1", "A-2", "A-3"]
    assert chancellor.position.topics == ["gov.executive", "gov.head", "gov.national"]
    assert [(w.rule, w.state) for w in chancellor.windows] == [
        ("A-1", EXPOSED),
        ("A-2", EXPOSED),
        ("A-3", RETAINED),
    ]
    assert chancellor.retention == Retention(rule="A-3", until=date(2020, 5, 13))
    historical = by_position[(await get_position_by_key(conn, "wikidata", "Q2")).id]
    assert historical.position.rules == [] and historical.windows == []
    assert historical.retention is None
    assert by_position[cabinet.id].windows == []

    later = await person_exposure(conn, olaf, date(2020, 6, 1))
    assert [(r.regime, r.state) for r in later.regimes] == [("A", EXPOSED)]
    assert (later.retained, later.retained_until) == (False, date(2020, 5, 13))
    narrowed = await person_exposure(conn, olaf, date(2020, 5, 10), ["B"])
    assert narrowed.regimes == [] and narrowed.retained is True

    t1 = await get_tenure_by_key(conn, "test", "T1")
    one = await tenure_exposure(conn, t1, date(2020, 5, 10))
    assert one is not None and one.retention == chancellor.retention
