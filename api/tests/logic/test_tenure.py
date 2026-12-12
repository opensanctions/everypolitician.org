from datetime import UTC, datetime

import pytest
import pytest_asyncio
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncConnection

from cadre.exc import InvalidWrite, Merged, NotFound
from cadre.logic.fact import facts_of
from cadre.logic.operation import Operation
from cadre.logic.person import (
    delete_person,
    get_person_by_key,
    merge_persons,
    write_person,
)
from cadre.logic.position import delete_position, get_position_by_key, write_position
from cadre.logic.retire import retire_facts
from cadre.logic.tenure import (
    DATE_FACTS,
    compatible_tenures,
    delete_tenure,
    fold_duplicate_tenures,
    get_tenure,
    get_tenure_by_key,
    list_tenures,
    read_tenure,
    refresh_tenures,
    same_term,
    tenure_ended_on,
    tenure_status_from_dates,
    write_tenure,
)
from cadre.logic.territory import write_territory
from cadre.model import Account, Level, Rank, Tenure, TenureStatus, record_table
from cadre.shapes.common import RecordRef
from cadre.shapes.fact import FactWrite
from cadre.shapes.person import PersonWrite
from cadre.shapes.position import PositionWrite
from cadre.shapes.tenure import TenureWrite
from cadre.shapes.territory import TerritoryWrite


def ref(namespace: str, key: str) -> RecordRef:
    return RecordRef(namespace=namespace, key=key)


def tenure(person: str, position: str, **kwargs: object) -> TenureWrite:
    data: dict[str, object] = {
        "person": ref("wikidata", person),
        "position": ref("wikidata", position),
    }
    data.update(kwargs)
    return TenureWrite.model_validate(data)


def dated(**dates: str) -> Tenure:
    base = {
        "id": 1,
        "person_namespace": "wikidata",
        "person_key": "Q1",
        "position_namespace": "wikidata",
        "position_key": "Q2",
        "status": "unknown",
        **dict.fromkeys(DATE_FACTS),
        "ended_on": None,
        "created_at": "2026-01-01T00:00:00Z",
        "updated_at": "2026-01-01T00:00:00Z",
        "changed_at": "2026-01-01T00:00:00Z",
    }
    return Tenure.model_validate({**base, **dates})


def dates(**values: str | list[str]) -> dict[str, list[FactWrite]]:
    return {
        prop: [
            FactWrite(value=v) for v in ([value] if isinstance(value, str) else value)
        ]
        for prop, value in values.items()
    }


@pytest_asyncio.fixture
async def ends(conn: AsyncConnection, op: Operation) -> None:
    data = TerritoryWrite(code="de", label="Germany", level=Level.national)
    await write_territory(conn, "rigour", "de", data, op)
    territory = ref("rigour", "de")
    for key, label in [("Q1", "Chancellor"), ("Q2", "Minister of Finance")]:
        position = PositionWrite(label=label, territory=territory)
        await write_position(conn, "wikidata", key, position, op)
    scholz = PersonWrite(label="Olaf Scholz", same_as=[ref("zavod", "scholz")])
    await write_person(conn, "wikidata", "Q10", scholz, op)
    await write_person(conn, "wikidata", "Q11", PersonWrite(label="Friedrich Merz"), op)


@pytest_asyncio.fixture
async def tenures(conn: AsyncConnection, ends: None, op: Operation) -> None:
    for key, data in [
        ("T1", tenure("Q10", "Q1", status="ended")),
        ("T2", tenure("Q11", "Q1", status="current")),
        ("T3", tenure("Q10", "Q2", status="ended")),
        ("T4", tenure("Q11", "Q2")),
    ]:
        await write_tenure(conn, "test", key, data, op)


async def person_id(conn: AsyncConnection, key: str) -> int:
    return (await get_person_by_key(conn, "wikidata", key)).id


async def position_id(conn: AsyncConnection, key: str) -> int:
    return (await get_position_by_key(conn, "wikidata", key)).id


@pytest.mark.asyncio
async def test_write_creates_then_updates_by_key(
    conn: AsyncConnection,
    ends: None,
    account: Account,
    op: Operation,
) -> None:
    data = TenureWrite(
        person=ref("zavod", "scholz"),
        position=ref("wikidata", "Q1"),
        facts=dates(startDate="2021-12-08"),
    )
    created, is_new = await write_tenure(conn, "wikidata", "Q100", data, op)
    assert is_new
    assert (created.person_namespace, created.person_key) == ("zavod", "scholz")
    assert created.status == TenureStatus.unknown and created.start_date == "2021-12-08"
    read = await read_tenure(conn, created)
    assert read.person == ref("zavod", "scholz")
    assert read.person_id == await person_id(conn, "Q10")
    assert read.position == ref("wikidata", "Q1")
    assert read.position_id == await position_id(conn, "Q1")
    assert {(r.namespace, r.key) for r in read.records} == {
        ("wikidata", "Q100"),
        ("ep", str(created.id)),
    }
    ended, is_new = await write_tenure(
        conn, "ep", str(created.id), TenureWrite(facts=dates(endDate="2025-05")), op
    )
    assert not is_new
    assert ended.person_key == "scholz" and ended.start_date == "2021-12-08"
    assert ended.end_date == "2025-05" and ended.status == TenureStatus.ended
    assert await get_tenure(conn, created.id) == ended
    assert await get_tenure_by_key(conn, "wikidata", "Q100") == ended


@pytest.mark.parametrize(
    ("data", "error", "loc"),
    [
        (TenureWrite(position=ref("wikidata", "Q1")), InvalidWrite, "person"),
        (TenureWrite(person=ref("wikidata", "Q10")), InvalidWrite, "position"),
        (tenure("Q1", "Q1"), NotFound, "person"),
        (tenure("Q10", "Q999"), NotFound, "position"),
    ],
    ids=["no person", "no position", "unknown person", "unknown position"],
)
@pytest.mark.asyncio
async def test_ends_name_an_existing_person_and_position(
    conn: AsyncConnection,
    ends: None,
    data: TenureWrite,
    error: type[InvalidWrite | NotFound],
    loc: str,
    op: Operation,
) -> None:
    with pytest.raises(error) as exc:
        await write_tenure(conn, "wikidata", "Q100", data, op)
    assert exc.value.loc == ("body", loc)


NOW = datetime(2026, 6, 1, tzinfo=UTC)


@pytest.mark.parametrize(
    ("picked", "stored", "status"),
    [
        ({}, TenureStatus.unknown, TenureStatus.unknown),
        ({"end_date": "2025"}, TenureStatus.unknown, TenureStatus.ended),
        ({"end_date": "2027-01"}, TenureStatus.unknown, TenureStatus.current),
        ({"end_date": "2026"}, TenureStatus.ended, TenureStatus.current),
        ({"end_date": "2025-12-31"}, TenureStatus.current, TenureStatus.ended),
        ({"term_end": "2026-05"}, TenureStatus.unknown, TenureStatus.ended),
        ({"term_end": "2029"}, TenureStatus.current, TenureStatus.current),
        ({"term_end": "2029"}, TenureStatus.unknown, TenureStatus.unknown),
        (
            {"start_date": "2027", "end_date": "2031"},
            TenureStatus.ended,
            TenureStatus.ended,
        ),
        ({}, TenureStatus.current, TenureStatus.current),
        (
            {"end_date": "2027", "died": "2026-03"},
            TenureStatus.current,
            TenureStatus.ended,
        ),
        (
            {"end_date": "2027", "died": "2030"},
            TenureStatus.unknown,
            TenureStatus.current,
        ),
    ],
    ids=[
        "no dates",
        "end passed",
        "end to come",
        "ended to current",
        "current to ended",
        "term passed",
        "term runs on, current kept",
        "term runs on, unknown kept",
        "not yet started",
        "never back to unknown",
        "holder died",
        "death to come ignored",
    ],
)
def test_status_follows_dates_without_falling_back_to_unknown(
    picked: dict[str, str], stored: TenureStatus, status: TenureStatus
) -> None:
    columns = {"start_date": None, "end_date": None, "term_end": None, **picked}
    died = picked.get("died")
    assert tenure_status_from_dates(columns, stored, NOW, died) == status


@pytest.mark.parametrize(
    ("picked", "died", "ended_on"),
    [
        ({"end_date": "2025-05-06", "term_end": "2025"}, None, "2025-05-06"),
        ({"term_end": "2025", "declaration_date": "2023-07"}, None, "2025"),
        ({"declaration_date": "2023-07"}, None, "2023-07"),
        ({}, None, None),
        ({"end_date": "2099"}, None, None),
        ({"end_date": "2099", "term_end": "2025"}, None, None),
        ({"end_date": "2025-05-06"}, "2024-01-01", "2024-01-01"),
        ({"end_date": "2025-05-06"}, "2025-12", "2025-05-06"),
        ({}, "2024", "2024"),
        ({"end_date": "2025"}, "2099", "2025"),
    ],
    ids=[
        "end date first",
        "term end next",
        "declaration last",
        "nothing",
        "future end is null",
        "future end hides a past term end",
        "earlier death wins",
        "later death loses",
        "death alone",
        "death to come ignored",
    ],
)
def test_ended_on_is_the_first_set_end_unless_still_to_come(
    picked: dict[str, str], died: str | None, ended_on: str | None
) -> None:
    columns = {"end_date": None, "term_end": None, "declaration_date": None, **picked}
    assert tenure_ended_on(columns, NOW, died) == ended_on


@pytest.mark.parametrize(
    "dead_first", [False, True], ids=["living survives", "dead survives"]
)
@pytest.mark.asyncio
async def test_the_holders_death_ends_the_tenure_from_either_write(
    conn: AsyncConnection,
    ends: None,
    account: Account,
    dead_first: bool,
    op: Operation,
) -> None:
    data = tenure("Q10", "Q1", facts=dates(endDate="2099"))
    written, _ = await write_tenure(conn, "test", "T1", data, op)
    assert written.status == TenureStatus.current and written.ended_on is None
    await conn.commit()
    died = PersonWrite(facts=dates(deathDate="2025-02"))
    await write_person(conn, "wikidata", "Q10", died, op)
    ended = await get_tenure(conn, written.id)
    assert ended.status == TenureStatus.ended and ended.ended_on == "2025-02"
    assert ended.changed_at > written.changed_at
    data = tenure("Q10", "Q2", facts=dates(endDate="2099"))
    created, _ = await write_tenure(conn, "test", "T2", data, op)
    assert created.status == TenureStatus.ended and created.ended_on == "2025-02"
    persons = [
        ("Q12", PersonWrite(label="Dead", facts=dates(deathDate="2024-03"))),
        ("Q13", PersonWrite(label="Living")),
    ]
    for key, person in persons if dead_first else reversed(persons):
        await write_person(conn, "wikidata", key, person, op)
    data = tenure("Q13", "Q1", facts=dates(endDate="2099"))
    living, _ = await write_tenure(conn, "test", "T3", data, op)
    assert living.status == TenureStatus.current and living.ended_on is None
    folded = PersonWrite(same_as=[ref("wikidata", "Q12")])
    await write_person(conn, "wikidata", "Q13", folded, op)
    merged = await get_tenure(conn, living.id)
    assert merged.status == TenureStatus.ended and merged.ended_on == "2024-03"


@pytest.mark.asyncio
async def test_sweep_moves_ended_on_and_status_as_the_clock_passes(
    conn: AsyncConnection,
    ends: None,
    account: Account,
    op: Operation,
) -> None:
    for key, person, end in [("T1", "Q10", "2099"), ("T2", "Q11", "2150")]:
        data = tenure(person, "Q1", facts=dates(endDate=end))
        await write_tenure(conn, "test", key, data, op)
    data = tenure("Q11", "Q2", facts=dates(endDate="2150"))
    await write_tenure(conn, "test", "T3", data, op)
    await write_tenure(conn, "test", "T4", tenure("Q10", "Q2", status="ended"), op)
    await conn.commit()
    before = await get_tenure_by_key(conn, "test", "T1")
    assert before.status == TenureStatus.current and before.ended_on is None
    now = datetime(2100, 1, 1, tzinfo=UTC)
    assert await refresh_tenures(conn, now) == 1
    after = await get_tenure_by_key(conn, "test", "T1")
    assert after.status == TenureStatus.ended and after.ended_on == "2099"
    assert after.changed_at > before.changed_at
    assert (await get_tenure_by_key(conn, "test", "T2")).status == TenureStatus.current
    died = PersonWrite(facts=dates(deathDate="2099"))
    await write_person(conn, "wikidata", "Q11", died, op)
    assert (await get_tenure_by_key(conn, "test", "T2")).ended_on is None
    assert await refresh_tenures(conn, now) == 2
    for key, ended_on in [("T2", "2099"), ("T3", "2099"), ("T4", None)]:
        swept = await get_tenure_by_key(conn, "test", key)
        assert swept.status == TenureStatus.ended and swept.ended_on == ended_on
    assert await refresh_tenures(conn, now) == 0


@pytest.mark.asyncio
async def test_date_columns_are_picked_from_facts(
    conn: AsyncConnection,
    ends: None,
    account: Account,
    op: Operation,
) -> None:
    facts = dates(
        startDate=["2021", "2021-12-08", "2019-05"],
        endDate=["2025", "2025-05-06"],
        periodStart="2021-10",
        periodEnd="2025",
        declarationDate=["2022", "2023-07"],
    )
    facts["endDate"].append(FactWrite(value="2030", rank=Rank.deprecated))
    created, _ = await write_tenure(
        conn, "test", "T1", tenure("Q10", "Q1", facts=facts), op
    )
    assert (created.start_date, created.end_date) == ("2019-05", "2025-05-06")
    assert (created.term_start, created.term_end) == ("2021-10", "2025")
    assert created.declaration_date == "2023-07"
    assert created.ended_on == "2025-05-06"
    assert created.status == TenureStatus.ended
    await conn.commit()

    end = next(
        f
        for f in (await facts_of(conn, "tenure", created.id))["endDate"]
        if f.value == "2025-05-06"
    )
    await retire_facts(conn, op, [end.id])
    repicked = await get_tenure(conn, created.id)
    assert repicked.end_date == "2025" and repicked.changed_at > created.changed_at
    assert repicked.ended_on == "2025"

    deprecated = {"endDate": [FactWrite(value="2025", rank=Rank.deprecated)]}
    resent, _ = await write_tenure(
        conn, "test", "T1", tenure("Q10", "Q1", facts=deprecated), op
    )
    assert resent.end_date is None and resent.ended_on == "2025"


@pytest.mark.parametrize(
    ("a", "b", "compatible"),
    [
        ({"start_date": "2021-12"}, {"term_start": "2021-12-08"}, True),
        ({"start_date": "2021"}, {"start_date": "2018"}, False),
        ({"term_end": "2025"}, {"term_end": "2024-12"}, False),
        ({"declaration_date": "2021"}, {"declaration_date": "2023"}, True),
    ],
    ids=[
        "other field",
        "start contradicts",
        "term end contradicts",
        "declaration is free",
    ],
)
def test_dates_are_compatible_unless_they_contradict(
    a: dict[str, str], b: dict[str, str], compatible: bool
) -> None:
    assert compatible_tenures(dated(**a), dated(**b)) is compatible
    assert compatible_tenures(dated(**b), dated(**a)) is compatible


@pytest.mark.parametrize(
    ("a", "b", "same"),
    [
        (
            {"start_date": "2021-12-08", "end_date": "2025-05-06"},
            {"start_date": "2021-12", "end_date": "2025-05"},
            True,
        ),
        (
            {"start_date": "2021-12"},
            {"start_date": "2021-12-08", "end_date": "2025-05"},
            True,
        ),
        (
            {"end_date": "2025-05"},
            {"start_date": "2021-12", "end_date": "2025-05-06"},
            True,
        ),
        ({"start_date": "2021-12"}, {"term_start": "2021-12-08"}, True),
        (
            {"start_date": "2023-02", "term_start": "2021-04"},
            {"start_date": "2021-04"},
            False,
        ),
        ({"start_date": "2021"}, {"start_date": "2021-12"}, False),
        (
            {"start_date": "2021-12", "end_date": "2025"},
            {"start_date": "2021-12", "end_date": "2025-05"},
            False,
        ),
        (
            {"start_date": "2021-12", "end_date": "2024"},
            {"start_date": "2021-12", "end_date": "2025-05"},
            False,
        ),
        ({}, {"start_date": "2021-12"}, False),
        (
            {"start_date": "2021-12", "declaration_date": "2022"},
            {"start_date": "2021-12", "declaration_date": "2023"},
            True,
        ),
    ],
    ids=[
        "both dates at the month",
        "start agrees, one end missing",
        "end agrees, one start missing",
        "start date against term start",
        "same-named contradiction blocks a cross match",
        "a year names no month",
        "ends neither agree nor contradict",
        "ends contradict",
        "no dates",
        "declaration is free",
    ],
)
def test_same_term_needs_month_agreement_on_a_start_or_an_end(
    a: dict[str, str], b: dict[str, str], same: bool
) -> None:
    assert same_term(dated(**a), dated(**b)) is same
    assert same_term(dated(**b), dated(**a)) is same


@pytest.mark.asyncio
async def test_write_folds_a_new_key_into_its_one_match(
    conn: AsyncConnection,
    ends: None,
    account: Account,
    op: Operation,
) -> None:
    data = tenure("Q10", "Q1", facts=dates(startDate="2021-12-08", endDate="2025-05"))
    first, _ = await write_tenure(conn, "test", "T1", data, op)
    data = TenureWrite(
        person=ref("zavod", "scholz"),
        position=ref("wikidata", "Q1"),
        facts=dates(startDate="2021-12"),
    )
    fold = Operation(op.account, op.authz, "test")
    folded, is_new = await write_tenure(conn, "wikidata", "Q100", data, fold)
    assert not is_new and folded.id == first.id
    (moved,) = [m for m in fold.moved if m.key == "Q100"]
    assert moved.to_id == first.id
    assert fold.touched == {("tenure", str(first.id)), ("tenure", str(moved.from_id))}
    assert folded.start_date == "2021-12-08" and folded.end_date == "2025-05"
    read = await read_tenure(conn, folded)
    assert {(r.namespace, r.key) for r in read.records} >= {
        ("test", "T1"),
        ("wikidata", "Q100"),
    }
    assert await get_tenure_by_key(conn, "wikidata", "Q100") == folded
    data = tenure("Q10", "Q1", facts=dates(startDate="2018-03"))
    other, is_new = await write_tenure(conn, "test", "T2", data, op)
    assert is_new and other.id != first.id

    ambiguous = [
        ("A", dates(startDate="2021-12", endDate="2025-05")),
        ("B", dates(startDate="2021-12", endDate="2025-07")),
        ("C", dates(startDate="2021-12")),
    ]
    ids = set()
    for key, facts in ambiguous:
        written, is_new = await write_tenure(
            conn, "test", key, tenure("Q11", "Q1", facts=facts), op
        )
        assert is_new
        ids.add(written.id)
    assert len(ids) == 3


@pytest.mark.asyncio
async def test_sweep_folds_the_duplicates_of_a_pair(
    conn: AsyncConnection,
    ends: None,
    account: Account,
    op: Operation,
) -> None:
    await write_person(conn, "wikidata", "Q12", PersonWrite(label="O. Scholz"), op)
    data = tenure("Q10", "Q1", facts=dates(startDate="2021-12"))
    first, _ = await write_tenure(conn, "test", "T1", data, op)
    data = tenure("Q12", "Q1", facts=dates(startDate="2021-12-08", endDate="2025-05"))
    second, is_new = await write_tenure(conn, "test", "T2", data, op)
    assert is_new
    for key, facts in [
        ("A", dates(startDate="2021-12", endDate="2025-05")),
        ("B", dates(startDate="2021-12", endDate="2025-07")),
        ("C", dates(startDate="2021-12")),
    ]:
        await write_tenure(conn, "test", key, tenure("Q11", "Q1", facts=facts), op)
    assert await fold_duplicate_tenures(conn) == 0

    await merge_persons(conn, [ref("wikidata", "Q10"), ref("wikidata", "Q12")], op)
    assert await fold_duplicate_tenures(conn) == 1
    survivor = await get_tenure_by_key(conn, "test", "T2")
    assert survivor.id == first.id
    assert survivor.end_date == "2025-05" and survivor.status == TenureStatus.ended
    with pytest.raises(Merged) as info:
        await get_tenure(conn, second.id)
    assert info.value.survivor_id == first.id
    merz = await person_id(conn, "Q11")
    results, _ = await list_tenures(conn, 10, 0, persons=[merz])
    assert len(results) == 3
    assert await fold_duplicate_tenures(conn) == 0


@pytest.mark.parametrize(
    ("persons", "positions", "statuses", "expected"),
    [
        (None, None, None, ["T1", "T2", "T3", "T4"]),
        (["Q10"], None, None, ["T1", "T3"]),
        (["Q10", "Q11"], ["Q2"], None, ["T3", "T4"]),
        (None, ["Q1"], [TenureStatus.current], ["T2"]),
        (None, None, [TenureStatus.ended, TenureStatus.unknown], ["T1", "T3", "T4"]),
        (["Q11"], None, [TenureStatus.ended], []),
    ],
)
@pytest.mark.asyncio
async def test_list_filters_by_person_position_and_status(
    conn: AsyncConnection,
    tenures: None,
    persons: list[str] | None,
    positions: list[str] | None,
    statuses: list[TenureStatus] | None,
    expected: list[str],
) -> None:
    person_ids = None
    if persons is not None:
        person_ids = [await person_id(conn, p) for p in persons]
    position_ids = None
    if positions is not None:
        position_ids = [await position_id(conn, p) for p in positions]
    results, total = await list_tenures(conn, 10, 0, person_ids, position_ids, statuses)
    ids = [(await get_tenure_by_key(conn, "test", k)).id for k in expected]
    assert [t.id for t in results] == ids
    assert total == len(expected)


@pytest.mark.asyncio
async def test_ends_follow_their_records(
    conn: AsyncConnection, ends: None, op: Operation
) -> None:
    data = TenureWrite(person=ref("zavod", "scholz"), position=ref("wikidata", "Q1"))
    created, _ = await write_tenure(conn, "test", "T1", data, op)
    merz = await person_id(conn, "Q11")
    await conn.execute(
        update(record_table)
        .where(record_table.c.resource == "person", record_table.c.key == "scholz")
        .values(resource_id=merz)
    )
    assert (await read_tenure(conn, created)).person_id == merz
    results, _ = await list_tenures(conn, 10, 0, persons=[merz])
    assert [t.id for t in results] == [created.id]


@pytest.mark.asyncio
async def test_ends_are_not_deleted_while_a_tenure_names_them(
    conn: AsyncConnection,
    tenures: None,
    op: Operation,
) -> None:
    scholz = await person_id(conn, "Q10")
    chancellor = await position_id(conn, "Q1")
    for delete_end, end_id in [
        (delete_person, scholz),
        (delete_position, chancellor),
    ]:
        with pytest.raises(InvalidWrite):
            await delete_end(conn, end_id, op)
    for key in ("T1", "T3"):
        await delete_tenure(conn, (await get_tenure_by_key(conn, "test", key)).id, op)
    await delete_person(conn, scholz, op)
    with pytest.raises(NotFound):
        await get_tenure_by_key(conn, "test", "T1")
    with pytest.raises(InvalidWrite):
        await delete_position(conn, chancellor, op)
