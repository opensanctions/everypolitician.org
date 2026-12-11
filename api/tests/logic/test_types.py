import pytest
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncConnection

from cadre.exc import InvalidWrite, NotFound
from cadre.logic.body import write_body
from cadre.logic.operation import Operation
from cadre.logic.position import write_position
from cadre.logic.types import (
    delete_body_type,
    delete_position_type,
    get_body_type,
    get_position_type,
    list_body_types,
    list_position_types,
    write_body_type,
    write_position_type,
)
from cadre.model import Account, Role
from cadre.shapes.body import BodyWrite
from cadre.shapes.common import RecordRef
from cadre.shapes.position import PositionWrite
from cadre.shapes.types import BodyTypeWrite, PositionTypeWrite

HEAD = "head_of_state"
MINISTER = "government.minister"


@pytest.mark.asyncio
async def test_write_creates_then_changes_given_fields(
    conn: AsyncConnection, op: Operation
) -> None:
    full = BodyTypeWrite(
        label="Central bank", topics=["gov.financial"], examples=["Bundesbank"]
    )
    first, created = await write_body_type(conn, "central_bank", full, op)
    assert created
    assert first.topics == ["gov.financial"]
    second, created = await write_body_type(
        conn, "central_bank", BodyTypeWrite(description="Issues money"), op
    )
    assert not created
    assert second.label == "Central bank" and second.topics == ["gov.financial"]
    assert second.description == "Issues money"
    assert second.created_at == first.created_at
    assert await get_body_type(conn, "central_bank") == second
    assert (await list_body_types(conn, 10, 0))[1] == 1


@pytest.mark.asyncio
async def test_changed_at_moves_only_when_a_value_changes(
    conn: AsyncConnection,
    op: Operation,
) -> None:
    data = BodyTypeWrite(label="Court", topics=["gov.judicial"])
    first, _ = await write_body_type(conn, "court", data, op)
    await conn.commit()
    same, _ = await write_body_type(conn, "court", data, op)
    await conn.commit()
    assert same.updated_at > first.updated_at
    assert same.changed_at == first.changed_at
    data.topics = []
    emptied, _ = await write_body_type(conn, "court", data, op)
    assert emptied.changed_at > same.changed_at


@pytest.mark.parametrize(
    "topics",
    [["gov.head"], ["gov.financial", "role.pep"], []],
)
def test_topics_must_be_ftm_topics(topics: list[str]) -> None:
    assert BodyTypeWrite(label="x", topics=topics).topics == topics
    for bad in (["gov.nonsense"], ["gov.head", ""]):
        with pytest.raises(ValidationError) as exc:
            PositionTypeWrite(role=Role.head, label="x", topics=topics + bad)
        assert exc.value.errors()[0]["loc"][0] == "topics"


@pytest.mark.asyncio
async def test_position_type_needs_a_known_body_type(
    conn: AsyncConnection, op: Operation
) -> None:
    data = PositionTypeWrite(body_type_code="court", role=Role.member, label="Judge")
    with pytest.raises(NotFound) as exc:
        await write_position_type(conn, "court.judge", data, op)
    assert exc.value.loc == ("body", "body_type_code")
    await write_body_type(conn, "court", BodyTypeWrite(label="Court"), op)
    position_type, created = await write_position_type(conn, "court.judge", data, op)
    assert created and position_type.body_type_code == "court"


@pytest.mark.asyncio
async def test_unknown_codes_are_not_found(
    conn: AsyncConnection, op: Operation
) -> None:
    with pytest.raises(NotFound):
        await get_body_type(conn, "nothing")
    with pytest.raises(NotFound):
        await get_position_type(conn, "nothing")
    with pytest.raises(NotFound):
        await delete_body_type(conn, "nothing", op)
    with pytest.raises(NotFound):
        await delete_position_type(conn, "nothing", op)


@pytest.mark.asyncio
async def test_delete_is_refused_while_referenced(
    conn: AsyncConnection,
    seeded: None,
    account: Account,
    op: Operation,
) -> None:
    with pytest.raises(InvalidWrite):
        await delete_body_type(conn, "government", op)
    with pytest.raises(InvalidWrite):
        await delete_position_type(conn, "government.head", op)
    await delete_position_type(conn, "government.junior", op)
    assert (await list_position_types(conn, 10, 0))[1] == 3
    await write_body_type(conn, "court", BodyTypeWrite(label="Court"), op)
    territory = RecordRef(namespace="rigour", key="eu")
    court = BodyWrite(label="CJEU", body_type_code="court", territory=territory)
    await write_body(conn, "wikidata", "Q4951", court, op)
    with pytest.raises(InvalidWrite):
        await delete_body_type(conn, "court", op)
    president = PositionWrite(
        label="President", territory=territory, position_type_code="government.junior"
    )
    await write_position_type(
        conn,
        "government.junior",
        PositionTypeWrite(role=Role.junior, label="Junior"),
        op,
    )
    await write_position(conn, "wikidata", "Q1", president, op)
    with pytest.raises(InvalidWrite):
        await delete_position_type(conn, "government.junior", op)


@pytest.mark.parametrize(
    ("rules", "regimes", "expected"),
    [
        (None, None, ["government.head", "government.junior", MINISTER, HEAD]),
        (["A-1"], None, ["government.head", HEAD]),
        (["A-1", "B-1"], None, ["government.head", MINISTER, HEAD]),
        (None, ["A"], ["government.head", MINISTER, HEAD]),
        (None, ["B"], [MINISTER]),
        (["A-2"], ["B"], [MINISTER]),
        (["A-1"], ["B"], []),
        (["X-1"], None, []),
    ],
)
@pytest.mark.asyncio
async def test_list_position_types_filters_by_rule_and_regime(
    conn: AsyncConnection,
    seeded: None,
    rules: list[str] | None,
    regimes: list[str] | None,
    expected: list[str],
) -> None:
    results, total = await list_position_types(
        conn, 10, 0, rules=rules, regimes=regimes
    )
    assert [t.code for t in results] == expected
    assert total == len(expected)
