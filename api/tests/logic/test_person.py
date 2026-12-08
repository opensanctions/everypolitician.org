import pytest
from sqlalchemy.ext.asyncio import AsyncConnection

from cadre.authz import Authz
from cadre.exc import InvalidWrite, NotFound
from cadre.logic.person import (
    LifeDates,
    birth_and_death_dates,
    delete_person,
    get_person,
    get_person_by_key,
    list_persons,
    read_person,
    write_person,
)
from cadre.logic.retire import retire_facts
from cadre.model import Account, Rank
from cadre.shapes.common import RecordRef
from cadre.shapes.fact import FactWrite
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


def names(**props: list[tuple[str, str | None]]) -> dict[str, list[FactWrite]]:
    return {
        prop: [FactWrite(value=value, lang=lang) for value, lang in values]
        for prop, values in props.items()
    }


@pytest.mark.parametrize(
    ("data", "label"),
    [
        (
            PersonWrite(label="Scholz", facts=names(name=[("Olaf Scholz", "eng")])),
            "Scholz",
        ),
        (
            PersonWrite(
                facts=names(name=[("Олаф Шольц", "rus"), ("Olaf Scholz", "eng")])
            ),
            "Olaf Scholz",
        ),
        (PersonWrite(facts=names(alias=[("O. Scholz", None)])), "O. Scholz"),
        (PersonWrite(), None),
        (PersonWrite(label=None), None),
    ],
    ids=["explicit label", "picked from names", "picked from aliases", "none", "null"],
)
@pytest.mark.asyncio
async def test_label_is_picked_from_names_only_when_missing(
    conn: AsyncConnection, account: Account, data: PersonWrite, label: str | None
) -> None:
    if label is None:
        with pytest.raises(InvalidWrite) as exc:
            await write_person(conn, "wikidata", "Q1", data, account)
        assert exc.value.loc == ("body", "label")
        return
    person, _ = await write_person(conn, "wikidata", "Q1", data, account)
    assert person.label == label
    kept, _ = await write_person(conn, "wikidata", "Q1", PersonWrite(), account)
    assert kept.label == label


@pytest.mark.asyncio
async def test_life_dates_are_picked_from_facts(
    conn: AsyncConnection, account: Account
) -> None:
    facts = {
        "birthDate": [
            FactWrite(value="1958"),
            FactWrite(value="1958-06-14"),
            FactWrite(value="1950", rank=Rank.deprecated),
        ],
        "deathDate": [FactWrite(value="2031-05"), FactWrite(value="2030")],
    }
    dead, _ = await write_person(
        conn, "wikidata", "Q1", PersonWrite(label="A", facts=facts), account
    )
    assert (dead.birth_date, dead.death_date) == ("1958-06-14", "2030")
    alive, _ = await write_person(conn, "wikidata", "Q2", PersonWrite(label="B"))
    assert (alive.birth_date, alive.death_date) == (None, None)
    assert await birth_and_death_dates(conn, [dead.id, alive.id]) == {
        dead.id: LifeDates(birth="1958-06-14", death="2030"),
        alive.id: LifeDates(birth=None, death=None),
    }
    await conn.commit()
    death = (await read_person(conn, dead)).facts["deathDate"]
    await retire_facts(conn, Authz(account), [f.id for f in death])
    assert (await get_person(conn, dead.id)).death_date is None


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
