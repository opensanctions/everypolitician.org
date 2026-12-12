import pytest
import pytest_asyncio
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncConnection

from cadre.exc import Conflict, Merged, NotFound
from cadre.logic.body import get_body_by_key, merge_bodies, write_body
from cadre.logic.operation import Operation
from cadre.logic.person import (
    get_person,
    get_person_by_key,
    list_persons,
    merge_persons,
    read_person,
    write_person,
)
from cadre.logic.position import (
    get_position_by_key,
    list_predecessors,
    list_successors,
    merge_positions,
    write_position,
    write_successor,
)
from cadre.logic.position_page import write_page
from cadre.logic.tenure import (
    get_tenure_by_key,
    list_tenures,
    merge_tenures,
    read_tenure,
    write_tenure,
)
from cadre.logic.territory import (
    get_territory,
    get_territory_by_key,
    list_territories,
    merge_territories,
    write_territory,
)
from cadre.model import (
    Account,
    Level,
    position_page_table,
    territory_table,
)
from cadre.shapes.body import BodyWrite
from cadre.shapes.common import RecordRef
from cadre.shapes.fact import FactWrite
from cadre.shapes.person import PersonWrite
from cadre.shapes.position import PositionWrite, SuccessorWrite
from cadre.shapes.position_page import PositionPageWrite
from cadre.shapes.tenure import TenureWrite
from cadre.shapes.territory import TerritoryWrite


def ref(namespace: str, key: str) -> RecordRef:
    return RecordRef(namespace=namespace, key=key)


def territory(label: str, **kwargs: object) -> TerritoryWrite:
    data: dict[str, object] = {"label": label, "level": Level.national}
    data.update(kwargs)
    return TerritoryWrite.model_validate(data)


def person(label: str | None = None, **kwargs: object) -> PersonWrite:
    if label is not None:
        kwargs["label"] = label
    return PersonWrite.model_validate(kwargs)


def position(label: str, **kwargs: object) -> PositionWrite:
    data: dict[str, object] = {"label": label, "territory": ref("rigour", "de")}
    data.update(kwargs)
    return PositionWrite.model_validate(data)


def tenure(person_key: str, position_key: str, **kwargs: object) -> TenureWrite:
    data: dict[str, object] = {
        "person": ref("wikidata", person_key),
        "position": ref("wikidata", position_key),
    }
    data.update(kwargs)
    return TenureWrite.model_validate(data)


def dated(**dates: str) -> dict[str, list[FactWrite]]:
    return {prop: [FactWrite(value=value)] for prop, value in dates.items()}


def name(value: str) -> dict[str, list[FactWrite]]:
    return {"name": [FactWrite(value=value)]}


@pytest_asyncio.fixture
async def germany(conn: AsyncConnection, op: Operation) -> None:
    await write_territory(conn, "rigour", "de", territory("Germany", code="de"), op)


@pytest_asyncio.fixture
async def chancellor(
    conn: AsyncConnection,
    germany: None,
    op: Operation,
) -> None:
    await write_position(conn, "wikidata", "Q1", position("Chancellor"), op)
    await write_position(conn, "wikidata", "Q2", position("Minister"), op)
    await write_person(conn, "wikidata", "Q10", person("Olaf Scholz"), op)
    await write_person(conn, "wikidata", "Q11", person("Friedrich Merz"), op)


@pytest.mark.asyncio
async def test_lowest_id_survives_with_every_record_and_fact(
    conn: AsyncConnection,
    account: Account,
    op: Operation,
) -> None:
    first, _ = await write_person(conn, "wikidata", "Q10", person("Olaf"), op)
    await write_person(
        conn, "zavod", "scholz", person("Scholz", facts=name("Olaf Scholz")), op
    )
    await write_person(conn, "ep", str(first.id), person(facts=name("O. Scholz")), op)
    await conn.commit()
    survivor = await merge_persons(
        conn, [ref("zavod", "scholz"), ref("wikidata", "Q10")], op
    )
    assert survivor.id == first.id
    assert survivor.label == "Olaf"
    assert survivor.changed_at > first.changed_at
    read = await read_person(conn, survivor)
    assert {(r.namespace, r.key) for r in read.records} == {
        ("ep", "1"),
        ("wikidata", "Q10"),
        ("ep", "2"),
        ("zavod", "scholz"),
    }
    assert {f.value for f in read.facts["name"]} == {"Olaf Scholz", "O. Scholz"}
    assert await get_person_by_key(conn, "zavod", "scholz") == survivor
    assert await get_person_by_key(conn, "ep", "2") == survivor


@pytest.mark.asyncio
async def test_a_merge_tells_its_operation_the_records_it_moved_and_its_resources(
    conn: AsyncConnection,
    op: Operation,
) -> None:
    for key in ("Q1", "Q2", "Q3"):
        await write_person(conn, "wikidata", key, person(key), op)
    merge = Operation(op.account, op.authz, "test")
    await merge_persons(conn, [ref("wikidata", "Q2"), ref("wikidata", "Q1")], merge)
    attach = Operation(op.account, op.authz, "test")
    data = PersonWrite(same_as=[ref("wikidata", "Q3")])
    await write_person(conn, "wikidata", "Q1", data, attach)

    for call, loser in [(merge, 2), (attach, 3)]:
        assert call.touched == {("person", "1"), ("person", str(loser))}
        assert {(m.namespace, m.key, m.from_id, m.to_id) for m in call.moved} == {
            ("ep", str(loser), loser, 1),
            ("wikidata", f"Q{loser}", loser, 1),
        }


@pytest.mark.asyncio
async def test_losers_are_tombstones_one_hop_from_the_survivor(
    conn: AsyncConnection,
    op: Operation,
) -> None:
    for key in ("Q1", "Q2", "Q3"):
        await write_person(conn, "wikidata", key, person(key), op)
    second = await merge_persons(
        conn, [ref("wikidata", "Q2"), ref("wikidata", "Q3")], op
    )
    assert second.id == 2
    survivor = await merge_persons(
        conn, [ref("wikidata", "Q1"), ref("wikidata", "Q3")], op
    )
    assert survivor.id == 1
    for loser in (2, 3):
        with pytest.raises(Merged) as info:
            await get_person(conn, loser)
        assert info.value.survivor_id == 1
    rows, total = await list_persons(conn, 10, 0)
    assert [p.id for p in rows] == [1] and total == 1
    again = await merge_persons(
        conn, [ref("wikidata", "Q1"), ref("wikidata", "Q2")], op
    )
    assert again == survivor
    with pytest.raises(NotFound) as exc:
        await merge_persons(conn, [ref("wikidata", "Q1"), ref("wikidata", "Q9")], op)
    assert exc.value.loc == ("body", "records", 1)


@pytest.mark.asyncio
async def test_tenure_ends_follow_the_merged_person(
    conn: AsyncConnection,
    chancellor: None,
    op: Operation,
) -> None:
    created, _ = await write_tenure(conn, "test", "T1", tenure("Q11", "Q1"), op)
    survivor = await merge_persons(
        conn, [ref("wikidata", "Q11"), ref("wikidata", "Q10")], op
    )
    assert (await read_tenure(conn, created)).person_id == survivor.id
    rows, _ = await list_tenures(conn, 10, 0, persons=[survivor.id])
    assert [t.id for t in rows] == [created.id]


@pytest.mark.asyncio
async def test_survivor_keeps_its_columns_and_fills_its_nulls(
    conn: AsyncConnection,
    germany: None,
    op: Operation,
) -> None:
    de = await get_territory_by_key(conn, "rigour", "de")
    await write_territory(conn, "rigour", "fr", territory("France", code="fr"), op)
    data = territory(
        "Deutschland", code="de-x", population=83_000_000, parent=ref("rigour", "fr")
    )
    loser, _ = await write_territory(conn, "wikidata", "Q183", data, op)
    survivor = await merge_territories(
        conn, [ref("wikidata", "Q183"), ref("rigour", "de")], op
    )
    assert survivor.id == de.id
    assert survivor.label == "Germany" and survivor.code == "de"
    assert survivor.population == 83_000_000 and survivor.parent_id is None

    async def code_of(territory_id: int) -> str | None:
        stmt = select(territory_table.c.code).where(
            territory_table.c.id == territory_id
        )
        return await conn.scalar(stmt)

    assert await code_of(loser.id) == "de-x"
    for keys, codes, kept in [
        (("Q2", "Q3"), ("prussia", "nowhere"), "prussia"),
        (("Q4", "Q5"), (None, "any"), "any"),
    ]:
        written = []
        for key, code in zip(keys, codes, strict=True):
            data = territory(key, code=code, parent=ref("rigour", "de"))
            written.append((await write_territory(conn, "wikidata", key, data, op))[0])
        merged = await merge_territories(conn, [ref("wikidata", k) for k in keys], op)
        assert merged.code == kept
        assert await code_of(written[1].id) == (codes[1] if codes[0] else None)


@pytest.mark.asyncio
async def test_rows_naming_the_loser_name_the_survivor(
    conn: AsyncConnection,
    chancellor: None,
    account: Account,
    op: Operation,
) -> None:
    de = ref("rigour", "de")
    await write_territory(conn, "wikidata", "Q100", territory("Bavaria", parent=de), op)
    await write_territory(conn, "wikidata", "Q101", territory("Bayern", parent=de), op)
    await write_territory(
        conn,
        "wikidata",
        "Q102",
        territory("Munich", parent=ref("wikidata", "Q101")),
        op,
    )
    bavaria = await merge_territories(
        conn, [ref("wikidata", "Q100"), ref("wikidata", "Q101")], op
    )
    munich = await get_territory_by_key(conn, "wikidata", "Q102")
    assert munich.parent_id == bavaria.id
    rows, _ = await list_territories(conn, 10, 0)
    assert [t.id for t in rows] == [1, 2, 4]
    await write_position(conn, "wikidata", "Q3", position("Vice-Chancellor"), op)
    await write_position(conn, "wikidata", "Q4", position("Deputy"), op)
    await write_successor(
        conn, "wikidata", "Q3", SuccessorWrite(successor=ref("wikidata", "Q1")), op
    )
    await write_successor(
        conn, "wikidata", "Q3", SuccessorWrite(successor=ref("wikidata", "Q2")), op
    )
    await write_successor(
        conn, "wikidata", "Q1", SuccessorWrite(successor=ref("wikidata", "Q4")), op
    )
    await write_successor(
        conn, "wikidata", "Q2", SuccessorWrite(successor=ref("wikidata", "Q4")), op
    )
    for key, url in (("Q1", "https://a"), ("Q2", "https://a"), ("Q2", "https://b")):
        await write_page(conn, "wikidata", key, PositionPageWrite(url=url), op)
    survivor = await merge_positions(
        conn, [ref("wikidata", "Q1"), ref("wikidata", "Q2")], op
    )
    vice = await get_position_by_key(conn, "wikidata", "Q3")
    deputy = await get_position_by_key(conn, "wikidata", "Q4")
    assert [s.successor_id for s in await list_successors(conn, vice.id)] == [
        survivor.id
    ]
    assert [p.predecessor_id for p in await list_predecessors(conn, deputy.id)] == [
        survivor.id
    ]
    stmt = select(position_page_table.c.url).where(
        position_page_table.c.position_id == survivor.id
    )
    assert {row.url for row in await conn.execute(stmt)} == {"https://a", "https://b"}
    assert (
        await conn.scalar(
            select(position_page_table.c.id).where(
                position_page_table.c.position_id == 2
            )
        )
        is None
    )


@pytest.mark.asyncio
async def test_a_position_never_merges_with_its_successor(
    conn: AsyncConnection,
    chancellor: None,
    account: Account,
    op: Operation,
) -> None:
    await write_successor(
        conn, "wikidata", "Q1", SuccessorWrite(successor=ref("wikidata", "Q2")), op
    )
    with pytest.raises(Conflict):
        await merge_positions(conn, [ref("wikidata", "Q2"), ref("wikidata", "Q1")], op)
    await write_position(conn, "wikidata", "Q3", position("Chancellor (copy)"), op)
    survivor = await merge_positions(
        conn, [ref("wikidata", "Q3"), ref("wikidata", "Q1")], op
    )
    assert survivor.id == 1


@pytest.mark.asyncio
async def test_a_territory_or_body_never_merges_with_an_ancestor(
    conn: AsyncConnection,
    germany: None,
    op: Operation,
) -> None:
    de = ref("rigour", "de")
    await write_territory(conn, "wikidata", "Q1", territory("Bavaria", parent=de), op)
    await write_territory(
        conn, "wikidata", "Q2", territory("Munich", parent=ref("wikidata", "Q1")), op
    )
    with pytest.raises(Conflict):
        await merge_territories(conn, [de, ref("wikidata", "Q2")], op)
    with pytest.raises(Conflict):
        await merge_territories(
            conn, [ref("wikidata", "Q1"), ref("wikidata", "Q2")], op
        )
    await write_body(
        conn, "wikidata", "Q10", BodyWrite(label="Government", territory=de), op
    )
    data = BodyWrite(label="Ministry", territory=de, parent=ref("wikidata", "Q10"))
    await write_body(conn, "wikidata", "Q11", data, op)
    with pytest.raises(Conflict):
        await merge_bodies(conn, [ref("wikidata", "Q11"), ref("wikidata", "Q10")], op)
    await write_body(
        conn, "wikidata", "Q12", BodyWrite(label="Cabinet", territory=de), op
    )
    survivor = await merge_bodies(
        conn, [ref("wikidata", "Q12"), ref("wikidata", "Q10")], op
    )
    assert (await get_body_by_key(conn, "wikidata", "Q12")) == survivor


@pytest.mark.asyncio
async def test_a_territory_merge_keeps_levels_in_order(
    conn: AsyncConnection,
    germany: None,
    op: Operation,
) -> None:
    de = ref("rigour", "de")
    data = territory("Bavaria", level=Level.regional, parent=de)
    await write_territory(conn, "wikidata", "Q1", data, op)
    await write_territory(conn, "wikidata", "Q2", territory("Bayern", parent=de), op)
    child = territory("Munich", parent=ref("wikidata", "Q2"))
    munich, _ = await write_territory(conn, "wikidata", "Q3", child, op)
    await conn.commit()
    with pytest.raises(Conflict):
        await merge_territories(
            conn, [ref("wikidata", "Q1"), ref("wikidata", "Q2")], op
        )
    await conn.rollback()
    bayern = await get_territory_by_key(conn, "wikidata", "Q2")
    assert (await get_territory(conn, munich.id)).parent_id == bayern.id


@pytest.mark.asyncio
async def test_a_rigour_territory_is_never_merged_away(
    conn: AsyncConnection,
    germany: None,
    op: Operation,
) -> None:
    await write_territory(conn, "rigour", "fr", territory("France", code="fr"), op)
    with pytest.raises(Conflict):
        await merge_territories(conn, [ref("rigour", "de"), ref("rigour", "fr")], op)
    data = territory("Deutschland", parent=ref("rigour", "fr"))
    await write_territory(conn, "wikidata", "Q183", data, op)
    survivor = await merge_territories(
        conn, [ref("wikidata", "Q183"), ref("rigour", "de")], op
    )
    assert survivor == await get_territory(conn, 1)


@pytest.mark.asyncio
async def test_tenures_merge_only_with_the_same_ends_and_agreeing_dates(
    conn: AsyncConnection,
    chancellor: None,
    account: Account,
    op: Operation,
) -> None:
    for key, ends, start in [
        ("T1", ("Q10", "Q1"), "2021-12-08"),
        ("T2", ("Q11", "Q1"), "2021"),
        ("T3", ("Q10", "Q1"), "2018"),
        ("T4", ("Q10", "Q2"), "2021"),
    ]:
        data = tenure(*ends, facts=dated(startDate=start))
        await write_tenure(conn, "test", key, data, op)
    t1 = ref("test", "T1")
    with pytest.raises(Conflict):
        await merge_tenures(conn, [t1, ref("test", "T2")], op)
    with pytest.raises(Conflict):
        await merge_tenures(conn, [t1, ref("test", "T3")], op)
    with pytest.raises(Conflict):
        await merge_tenures(conn, [t1, ref("test", "T4")], op)
    await write_person(
        conn,
        "wikidata",
        "Q10",
        person("Olaf Scholz", same_as=[ref("wikidata", "Q11")]),
        op,
    )
    await write_tenure(
        conn,
        "test",
        "T5",
        tenure("Q11", "Q1", facts=dated(startDate="2021", endDate="2025-05-06")),
        op,
    )
    survivor = await merge_tenures(conn, [ref("test", "T5"), t1], op)
    assert survivor == await get_tenure_by_key(conn, "test", "T1")
    assert survivor.start_date == "2021-12-08" and survivor.end_date == "2025-05-06"
