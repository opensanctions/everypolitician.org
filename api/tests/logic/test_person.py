import pytest
from sqlalchemy.ext.asyncio import AsyncConnection

from cadre.exc import InvalidWrite, NotFound
from cadre.logic.person import (
    delete_person,
    get_person,
    get_person_by_key,
    list_persons,
    read_person,
    write_person,
)
from cadre.shapes.common import RecordRef
from cadre.shapes.person import PersonWrite


@pytest.mark.asyncio
async def test_write_creates_then_updates_by_key(conn: AsyncConnection) -> None:
    created, is_new = await write_person(
        conn, "wikidata", "Q61053", PersonWrite(label="Olaf Scholz")
    )
    assert is_new
    same_as = [RecordRef(namespace="zavod", key="de-scholz")]
    updated, is_new = await write_person(
        conn, "ep", str(created.id), PersonWrite(label="Scholz", same_as=same_as)
    )
    assert not is_new
    assert updated.id == created.id and updated.label == "Scholz"
    read = await read_person(conn, updated)
    assert {(r.namespace, r.key) for r in read.records} == {
        ("wikidata", "Q61053"),
        ("zavod", "de-scholz"),
        ("ep", str(created.id)),
    }
    assert await get_person(conn, created.id) == updated
    assert await get_person_by_key(conn, "zavod", "de-scholz") == updated


@pytest.mark.parametrize(
    "data",
    [PersonWrite(), PersonWrite(label=None)],
    ids=["left out", "null"],
)
@pytest.mark.asyncio
async def test_label_is_required(conn: AsyncConnection, data: PersonWrite) -> None:
    with pytest.raises(InvalidWrite) as exc:
        await write_person(conn, "wikidata", "Q1", data)
    assert exc.value.loc == ("body", "label")


@pytest.mark.asyncio
async def test_delete_frees_the_keys(conn: AsyncConnection) -> None:
    person, _ = await write_person(conn, "wikidata", "Q1", PersonWrite(label="A"))
    await write_person(conn, "wikidata", "Q2", PersonWrite(label="B"))
    await delete_person(conn, person.id)
    with pytest.raises(NotFound):
        await get_person(conn, person.id)
    assert (await list_persons(conn, 10, 0))[1] == 1
    again, is_new = await write_person(conn, "wikidata", "Q1", PersonWrite(label="A"))
    assert is_new and again.id != person.id
