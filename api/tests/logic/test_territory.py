import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from cadre.exc import Conflict, InvalidWrite, NotFound
from cadre.logic.territory import (
    get_territory,
    get_territory_by_key,
    list_territories,
    read_territory,
    write_territory,
)
from cadre.shapes.common import RecordRef
from cadre.shapes.territory import Level, Status, TerritoryWrite


def germany(**kwargs: object) -> TerritoryWrite:
    data: dict[str, object] = {
        "code": "de",
        "label": "Germany",
        "level": Level.national,
    }
    data.update(kwargs)
    return TerritoryWrite.model_validate(data)


def ref(namespace: str, key: str) -> RecordRef:
    return RecordRef(namespace=namespace, key=key)


@pytest.mark.asyncio
async def test_write_creates_territory_with_its_records(session: AsyncSession) -> None:
    territory, created = await write_territory(session, "rigour", "de", germany())
    assert created
    assert territory.code == "de"
    assert territory.is_fixed is False
    assert territory.status == Status.active
    read = await read_territory(session, territory)
    assert {(r.namespace, r.key) for r in read.records} == {
        ("rigour", "de"),
        ("ep", str(territory.id)),
    }
    assert await get_territory(session, territory.id) is territory
    assert await get_territory_by_key(session, "rigour", "de") is territory
    assert await get_territory_by_key(session, "ep", str(territory.id)) is territory


@pytest.mark.asyncio
async def test_write_updates_the_territory_holding_the_key(
    session: AsyncSession,
) -> None:
    first, _ = await write_territory(session, "rigour", "de", germany())
    second, created = await write_territory(
        session, "rigour", "de", germany(label="Deutschland", is_country=True)
    )
    assert not created
    assert second.id == first.id
    assert second.label == "Deutschland"
    assert second.is_country is True
    assert (await list_territories(session, 10, 0))[1] == 1


@pytest.mark.asyncio
async def test_ep_keys_address_existing_ids_only(session: AsyncSession) -> None:
    territory, _ = await write_territory(session, "rigour", "de", germany())
    updated, created = await write_territory(
        session, "ep", str(territory.id), germany(label="Deutschland")
    )
    assert not created and updated.id == territory.id
    with pytest.raises(NotFound):
        await write_territory(session, "ep", "999", germany())


@pytest.mark.asyncio
async def test_parent_is_resolved_by_record(session: AsyncSession) -> None:
    de, _ = await write_territory(session, "rigour", "de", germany())
    bw = TerritoryWrite(
        code="de-bw",
        label="Baden-Württemberg",
        level=Level.regional,
        parent=ref("rigour", "de"),
    )
    territory, _ = await write_territory(session, "rigour", "de-bw", bw)
    assert territory.parent_id == de.id
    with pytest.raises(NotFound) as missing:
        await write_territory(
            session, "rigour", "fr", germany(code="fr", parent=ref("rigour", "xx"))
        )
    assert missing.value.loc == ("body", "parent")
    with pytest.raises(InvalidWrite) as own:
        await write_territory(
            session, "rigour", "de", germany(parent=ref("rigour", "de"))
        )
    assert own.value.loc == ("body", "parent")


@pytest.mark.asyncio
async def test_same_as_attaches_records(session: AsyncSession) -> None:
    data = germany(same_as=[ref("wikidata", "Q183"), ref("geonames", "2921044")])
    territory, _ = await write_territory(session, "rigour", "de", data)
    assert await get_territory_by_key(session, "wikidata", "Q183") is territory
    assert await get_territory_by_key(session, "geonames", "2921044") is territory
    await write_territory(session, "rigour", "fr", germany(code="fr"))
    with pytest.raises(Conflict) as info:
        await write_territory(
            session, "rigour", "fr", germany(code="fr", same_as=[ref("rigour", "de")])
        )
    assert info.value.loc == ("body", "same_as", 0)
    with pytest.raises(InvalidWrite):
        await write_territory(
            session,
            "rigour",
            "fr",
            germany(code="fr", same_as=[ref("wikidata", "183")]),
        )


@pytest.mark.asyncio
async def test_code_is_unique(session: AsyncSession) -> None:
    await write_territory(session, "rigour", "de", germany())
    with pytest.raises(InvalidWrite) as info:
        await write_territory(session, "rigour", "fr", germany())
    assert info.value.loc == ("body", "code")
    territory, _ = await write_territory(session, "rigour", "fr", germany(code=None))
    assert territory.code is None


@pytest.mark.asyncio
async def test_key_format_is_checked_on_write(session: AsyncSession) -> None:
    with pytest.raises(InvalidWrite) as info:
        await write_territory(session, "Rigour", "de", germany())
    assert info.value.loc == ("path",)


@pytest.mark.asyncio
async def test_unknown_territory_is_not_found(session: AsyncSession) -> None:
    with pytest.raises(NotFound):
        await get_territory(session, 999)
    with pytest.raises(NotFound):
        await get_territory_by_key(session, "rigour", "xx")


@pytest.mark.asyncio
async def test_list_pages_in_id_order(session: AsyncSession) -> None:
    for code in ["de", "fr", "it"]:
        await write_territory(session, "rigour", code, germany(code=code))
    rows, total = await list_territories(session, limit=2, offset=1)
    assert total == 3
    assert [r.code for r in rows] == ["fr", "it"]
