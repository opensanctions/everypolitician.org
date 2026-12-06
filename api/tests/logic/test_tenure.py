import pytest
import pytest_asyncio
from pydantic import ValidationError
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncConnection

from cadre.exc import InvalidWrite, NotFound
from cadre.logic.person import delete_person, get_person_by_key, write_person
from cadre.logic.position import delete_position, get_position_by_key, write_position
from cadre.logic.tenure import (
    delete_tenure,
    get_tenure,
    get_tenure_by_key,
    list_tenures,
    read_tenure,
    write_tenure,
)
from cadre.logic.territory import write_territory
from cadre.model import Level, Tenure, TenureStatus, compatible_dates, record_table
from cadre.shapes.common import RecordRef
from cadre.shapes.person import PersonWrite
from cadre.shapes.position import PositionWrite
from cadre.shapes.tenure import DATE_FIELDS, TenureWrite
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


@pytest_asyncio.fixture
async def ends(conn: AsyncConnection) -> None:
    data = TerritoryWrite(code="de", label="Germany", level=Level.national)
    await write_territory(conn, "rigour", "de", data)
    territory = ref("rigour", "de")
    for key, label in [("Q1", "Chancellor"), ("Q2", "Minister of Finance")]:
        position = PositionWrite(label=label, territory=territory)
        await write_position(conn, "wikidata", key, position)
    scholz = PersonWrite(label="Olaf Scholz", same_as=[ref("zavod", "scholz")])
    await write_person(conn, "wikidata", "Q10", scholz)
    await write_person(conn, "wikidata", "Q11", PersonWrite(label="Friedrich Merz"))


@pytest_asyncio.fixture
async def tenures(conn: AsyncConnection, ends: None) -> None:
    for key, data in [
        ("T1", tenure("Q10", "Q1", status="ended")),
        ("T2", tenure("Q11", "Q1", status="current")),
        ("T3", tenure("Q10", "Q2", status="ended")),
        ("T4", tenure("Q11", "Q2")),
    ]:
        await write_tenure(conn, "test", key, data)


async def person_id(conn: AsyncConnection, key: str) -> int:
    return (await get_person_by_key(conn, "wikidata", key)).id


async def position_id(conn: AsyncConnection, key: str) -> int:
    return (await get_position_by_key(conn, "wikidata", key)).id


@pytest.mark.asyncio
async def test_write_creates_then_updates_by_key(
    conn: AsyncConnection, ends: None
) -> None:
    data = TenureWrite(
        person=ref("zavod", "scholz"),
        position=ref("wikidata", "Q1"),
        start_date="2021-12-08",
    )
    created, is_new = await write_tenure(conn, "wikidata", "Q100", data)
    assert is_new
    assert (created.person_namespace, created.person_key) == ("zavod", "scholz")
    assert created.status == TenureStatus.unknown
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
        conn,
        "ep",
        str(created.id),
        TenureWrite(end_date="2025-05", status=TenureStatus.ended),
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
) -> None:
    with pytest.raises(error) as exc:
        await write_tenure(conn, "wikidata", "Q100", data)
    assert exc.value.loc == ("body", loc)


@pytest.mark.parametrize(
    ("value", "cleaned"),
    [
        ("2019", "2019"),
        ("2019-05", "2019-05"),
        ("2019-5", "2019-05"),
        ("2019-05-03", "2019-05-03"),
        ("yesterday", None),
        ("20190503", None),
    ],
)
def test_dates_are_cleaned_ftm_dates(value: str, cleaned: str | None) -> None:
    fields = ("start_date", "end_date", "term_start", "term_end", "declaration_date")
    for field in fields:
        if cleaned is not None:
            assert getattr(TenureWrite.model_validate({field: value}), field) == cleaned
        else:
            with pytest.raises(ValidationError):
                TenureWrite.model_validate({field: value})


@pytest.mark.parametrize(
    ("a", "b", "compatible"),
    [
        ({}, {"start_date": "2021"}, True),
        ({"start_date": "2021"}, {"start_date": "2021-12-08"}, True),
        ({"start_date": "2021-12"}, {"term_start": "2021-12-08"}, True),
        ({"start_date": "2021"}, {"start_date": "2018"}, False),
        ({"end_date": "2025-05-06"}, {"end_date": "2025-05-07"}, False),
        ({"term_end": "2025"}, {"term_end": "2024-12"}, False),
        ({"declaration_date": "2021"}, {"declaration_date": "2023"}, True),
    ],
    ids=[
        "missing",
        "coarser",
        "other field",
        "other year",
        "other day",
        "other month",
        "declaration is free",
    ],
)
def test_dates_are_compatible_unless_they_contradict(
    a: dict[str, str], b: dict[str, str], compatible: bool
) -> None:
    def row(dates: dict[str, str]) -> Tenure:
        base = {
            "id": 1,
            "person_namespace": "wikidata",
            "person_key": "Q1",
            "position_namespace": "wikidata",
            "position_key": "Q2",
            "status": "unknown",
            **dict.fromkeys(DATE_FIELDS),
            "created_at": "2026-01-01T00:00:00Z",
            "updated_at": "2026-01-01T00:00:00Z",
            "changed_at": "2026-01-01T00:00:00Z",
        }
        return Tenure.model_validate({**base, **dates})

    assert compatible_dates(row(a), row(b)) is compatible
    assert compatible_dates(row(b), row(a)) is compatible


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
async def test_ends_follow_their_records(conn: AsyncConnection, ends: None) -> None:
    data = TenureWrite(person=ref("zavod", "scholz"), position=ref("wikidata", "Q1"))
    created, _ = await write_tenure(conn, "test", "T1", data)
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
    conn: AsyncConnection, tenures: None
) -> None:
    scholz = await person_id(conn, "Q10")
    chancellor = await position_id(conn, "Q1")
    for delete_end, end_id in [
        (delete_person, scholz),
        (delete_position, chancellor),
    ]:
        with pytest.raises(InvalidWrite):
            await delete_end(conn, end_id)
    for key in ("T1", "T3"):
        await delete_tenure(conn, (await get_tenure_by_key(conn, "test", key)).id)
    await delete_person(conn, scholz)
    with pytest.raises(NotFound):
        await get_tenure_by_key(conn, "test", "T1")
    with pytest.raises(InvalidWrite):
        await delete_position(conn, chancellor)
