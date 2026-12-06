import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncConnection

from cadre.exc import NotFound
from cadre.logic.body import get_body_by_key, write_body
from cadre.logic.position import (
    delete_position,
    get_position,
    get_position_by_key,
    list_positions,
    read_position,
    write_position,
)
from cadre.logic.territory import get_territory_by_key, write_territory
from cadre.logic.types import write_body_type, write_position_type
from cadre.model import Level, Role, Status
from cadre.shapes.body import BodyWrite
from cadre.shapes.common import RecordRef
from cadre.shapes.position import PositionWrite
from cadre.shapes.territory import TerritoryWrite
from cadre.shapes.types import BodyTypeWrite, PositionTypeWrite


def ref(namespace: str, key: str) -> RecordRef:
    return RecordRef(namespace=namespace, key=key)


def position(label: str, territory: str = "de", **kwargs: object) -> PositionWrite:
    data: dict[str, object] = {"label": label, "territory": ref("rigour", territory)}
    data.update(kwargs)
    return PositionWrite.model_validate(data)


@pytest_asyncio.fixture
async def places(conn: AsyncConnection) -> None:
    for code in ("de", "fr"):
        data = TerritoryWrite(code=code, label=code, level=Level.national)
        await write_territory(conn, "rigour", code, data)
    await write_body_type(conn, "government", BodyTypeWrite(label="Government"))
    for code in ("government.minister", "government.head"):
        position_type = PositionTypeWrite(role=Role.member, label=code)
        await write_position_type(conn, code, position_type)
    government = BodyWrite(label="Bundesregierung", territory=ref("rigour", "de"))
    await write_body(conn, "wikidata", "Q154353", government)


@pytest_asyncio.fixture
async def positions(conn: AsyncConnection, places: None) -> None:
    for key, data in [
        (
            "Q1",
            position(
                "Chancellor",
                position_type_code="government.head",
                body=ref("wikidata", "Q154353"),
            ),
        ),
        (
            "Q2",
            position(
                "Minister of Finance",
                position_type_code="government.minister",
                body=ref("wikidata", "Q154353"),
            ),
        ),
        ("Q3", position("Mayor of Munich")),
        ("Q4", position("Prime Minister", "fr", position_type_code="government.head")),
    ]:
        await write_position(conn, "wikidata", key, data)


@pytest.mark.asyncio
async def test_write_creates_then_updates_by_key(
    conn: AsyncConnection, places: None
) -> None:
    de = await get_territory_by_key(conn, "rigour", "de")
    government = await get_body_by_key(conn, "wikidata", "Q154353")
    created, is_new = await write_position(
        conn,
        "wikidata",
        "Q1",
        position("Chancellor", body=ref("wikidata", "Q154353"), expected_size=1),
    )
    assert is_new
    assert created.territory_id == de.id and created.body_id == government.id
    assert created.position_type_code is None
    assert created.status == Status.active
    read = await read_position(conn, created)
    assert {(r.namespace, r.key) for r in read.records} == {
        ("wikidata", "Q1"),
        ("ep", str(created.id)),
    }
    assert await get_position(conn, created.id) == created
    assert await get_position_by_key(conn, "ep", str(created.id)) == created


@pytest.mark.asyncio
async def test_alignment_survives_a_partial_write(
    conn: AsyncConnection, places: None
) -> None:
    await write_position(conn, "wikidata", "Q1", position("Chancellor"))
    aligned, _ = await write_position(
        conn, "wikidata", "Q1", PositionWrite(position_type_code="government.head")
    )
    assert aligned.label == "Chancellor"
    relabeled, _ = await write_position(
        conn, "wikidata", "Q1", position("Federal Chancellor")
    )
    assert relabeled.position_type_code == "government.head"
    assert relabeled.label == "Federal Chancellor"


@pytest.mark.parametrize(
    ("data", "loc"),
    [
        (position("X", "xx"), ("body", "territory")),
        (position("X", body=ref("wikidata", "Q999")), ("body", "body")),
        (position("X", position_type_code="nothing"), ("body", "position_type_code")),
    ],
    ids=["territory", "body", "position type"],
)
@pytest.mark.asyncio
async def test_unknown_references_are_not_found(
    conn: AsyncConnection, places: None, data: PositionWrite, loc: tuple[str, ...]
) -> None:
    with pytest.raises(NotFound) as exc:
        await write_position(conn, "wikidata", "Q1", data)
    assert exc.value.loc == loc


@pytest.mark.asyncio
async def test_delete_removes_the_position(
    conn: AsyncConnection, positions: None
) -> None:
    chancellor = await get_position_by_key(conn, "wikidata", "Q1")
    await delete_position(conn, chancellor.id)
    with pytest.raises(NotFound):
        await get_position_by_key(conn, "wikidata", "Q1")
    assert (await list_positions(conn, 10, 0))[1] == 3


@pytest.mark.parametrize(
    ("territories", "bodies", "position_types", "aligned", "expected"),
    [
        (None, None, None, None, ["Q1", "Q2", "Q3", "Q4"]),
        (["de"], None, None, None, ["Q1", "Q2", "Q3"]),
        (["de"], None, ["government.head"], None, ["Q1"]),
        (
            None,
            None,
            ["government.head", "government.minister"],
            None,
            ["Q1", "Q2", "Q4"],
        ),
        (None, ["Q154353"], None, None, ["Q1", "Q2"]),
        (None, None, None, True, ["Q1", "Q2", "Q4"]),
        (None, None, None, False, ["Q3"]),
        (["fr"], None, None, False, []),
    ],
)
@pytest.mark.asyncio
async def test_list_filters_by_territory_body_type_and_alignment(
    conn: AsyncConnection,
    positions: None,
    territories: list[str] | None,
    bodies: list[str] | None,
    position_types: list[str] | None,
    aligned: bool | None,
    expected: list[str],
) -> None:
    territory_ids = None
    if territories is not None:
        territory_ids = [
            (await get_territory_by_key(conn, "rigour", t)).id for t in territories
        ]
    body_ids = None
    if bodies is not None:
        body_ids = [(await get_body_by_key(conn, "wikidata", b)).id for b in bodies]
    results, total = await list_positions(
        conn, 10, 0, territory_ids, body_ids, position_types, aligned
    )
    ids = [(await get_position_by_key(conn, "wikidata", k)).id for k in expected]
    assert [p.id for p in results] == ids
    assert total == len(expected)
