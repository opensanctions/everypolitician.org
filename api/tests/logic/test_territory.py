import pytest
from sqlalchemy.ext.asyncio import AsyncConnection

from cadre.exc import InvalidWrite, NotFound
from cadre.logic.territory import (
    delete_territory,
    expand_territories,
    get_territory,
    get_territory_by_key,
    list_territories,
    read_territory,
    territories_below,
    write_territory,
)
from cadre.model import Level, Status
from cadre.shapes.common import RecordRef
from cadre.shapes.reconcile import TerritoryScope
from cadre.shapes.territory import TerritoryWrite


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
async def test_write_creates_territory_with_its_records(conn: AsyncConnection) -> None:
    territory, created = await write_territory(conn, "rigour", "de", germany())
    assert created
    assert territory.code == "de"
    assert territory.status == Status.active
    read = await read_territory(conn, territory)
    assert {(r.namespace, r.key) for r in read.records} == {
        ("rigour", "de"),
        ("ep", str(territory.id)),
    }
    assert await get_territory(conn, territory.id) == territory
    assert await get_territory_by_key(conn, "rigour", "de") == territory
    assert await get_territory_by_key(conn, "ep", str(territory.id)) == territory


@pytest.mark.asyncio
async def test_write_updates_the_territory_holding_the_key(
    conn: AsyncConnection,
) -> None:
    first, _ = await write_territory(conn, "rigour", "de", germany())
    second, created = await write_territory(
        conn,
        "rigour",
        "de",
        germany(label="Deutschland", is_country=True, population=83_000_000),
    )
    assert not created
    assert second.id == first.id
    assert second.label == "Deutschland"
    assert second.is_country is True
    assert second.population == 83_000_000
    assert (await list_territories(conn, 10, 0))[1] == 1


@pytest.mark.asyncio
async def test_ep_keys_address_existing_ids_only(conn: AsyncConnection) -> None:
    territory, _ = await write_territory(conn, "rigour", "de", germany())
    updated, created = await write_territory(
        conn, "ep", str(territory.id), germany(label="Deutschland")
    )
    assert not created and updated.id == territory.id
    with pytest.raises(NotFound):
        await write_territory(conn, "ep", "999", germany())


@pytest.mark.asyncio
async def test_parent_is_resolved_by_record(conn: AsyncConnection) -> None:
    de, _ = await write_territory(conn, "rigour", "de", germany())
    bw = TerritoryWrite(
        code="de-bw",
        label="Baden-Württemberg",
        level=Level.regional,
        parent=ref("rigour", "de"),
    )
    territory, _ = await write_territory(conn, "rigour", "de-bw", bw)
    assert territory.parent_id == de.id
    with pytest.raises(NotFound) as missing:
        await write_territory(
            conn, "rigour", "fr", germany(code="fr", parent=ref("rigour", "xx"))
        )
    assert missing.value.loc == ("body", "parent")
    for parent in ("de", "de-bw"):
        with pytest.raises(InvalidWrite) as own:
            data = germany(parent=ref("rigour", parent))
            await write_territory(conn, "rigour", "de", data)
        assert own.value.loc == ("body", "parent")


@pytest.mark.asyncio
async def test_same_as_attaches_records_and_merges_their_holders(
    conn: AsyncConnection,
) -> None:
    data = germany(same_as=[ref("wikidata", "Q183"), ref("geonames", "2921044")])
    territory, _ = await write_territory(conn, "rigour", "de", data)
    assert await get_territory_by_key(conn, "wikidata", "Q183") == territory
    assert await get_territory_by_key(conn, "geonames", "2921044") == territory
    attached, created = await write_territory(
        conn, "wikidata", "Q2", germany(code=None, same_as=[ref("rigour", "de")])
    )
    assert not created and attached.id == territory.id
    await write_territory(conn, "rigour", "eu", germany(code="eu", label="EU"))
    data = germany(code=None, label="DE", parent=ref("rigour", "eu"))
    await write_territory(conn, "wikidata", "Q3", data)
    merged, created = await write_territory(
        conn, "rigour", "de", germany(same_as=[ref("wikidata", "Q3")])
    )
    assert not created and merged.id == territory.id
    assert await get_territory_by_key(conn, "wikidata", "Q3") == merged
    with pytest.raises(InvalidWrite):
        await write_territory(
            conn,
            "rigour",
            "fr",
            germany(code="fr", same_as=[ref("wikidata", "183")]),
        )


@pytest.mark.asyncio
async def test_code_is_unique(conn: AsyncConnection) -> None:
    await write_territory(conn, "rigour", "de", germany())
    with pytest.raises(InvalidWrite) as info:
        await write_territory(conn, "rigour", "fr", germany())
    assert info.value.loc == ("body", "code")
    territory, _ = await write_territory(conn, "rigour", "fr", germany(code=None))
    assert territory.code is None


@pytest.mark.asyncio
async def test_key_format_is_checked_on_write(conn: AsyncConnection) -> None:
    with pytest.raises(InvalidWrite) as info:
        await write_territory(conn, "Rigour", "de", germany())
    assert info.value.loc == ("path",)


@pytest.mark.asyncio
async def test_unknown_territory_is_not_found(conn: AsyncConnection) -> None:
    with pytest.raises(NotFound):
        await get_territory(conn, 999)
    with pytest.raises(NotFound):
        await get_territory_by_key(conn, "rigour", "xx")


@pytest.mark.asyncio
async def test_list_pages_in_id_order(conn: AsyncConnection) -> None:
    for code in ["de", "fr", "it"]:
        await write_territory(conn, "rigour", code, germany(code=code))
    rows, total = await list_territories(conn, limit=2, offset=1)
    assert total == 3
    assert [r.code for r in rows] == ["fr", "it"]


@pytest.mark.asyncio
async def test_changed_at_moves_on_new_values_and_records(
    conn: AsyncConnection,
) -> None:
    first, _ = await write_territory(conn, "rigour", "de", germany())
    await conn.commit()
    same, _ = await write_territory(conn, "rigour", "de", germany())
    await conn.commit()
    assert same.updated_at > first.updated_at
    assert same.changed_at == first.changed_at
    relabeled, _ = await write_territory(conn, "rigour", "de", germany(label="DE"))
    await conn.commit()
    assert relabeled.changed_at > same.changed_at
    data = germany(label="DE", same_as=[ref("wikidata", "Q183")])
    linked, _ = await write_territory(conn, "rigour", "de", data)
    await conn.commit()
    assert linked.changed_at > relabeled.changed_at
    again, _ = await write_territory(conn, "rigour", "de", data)
    assert again.changed_at == linked.changed_at


@pytest.mark.asyncio
async def test_delete_frees_the_keys_unless_referred_to(conn: AsyncConnection) -> None:
    de, _ = await write_territory(
        conn, "rigour", "de", germany(same_as=[ref("wikidata", "Q183")])
    )
    bw_data = germany(code="de-bw", parent=ref("rigour", "de"))
    bw, _ = await write_territory(conn, "rigour", "de-bw", bw_data)
    with pytest.raises(InvalidWrite):
        await delete_territory(conn, de.id)
    await delete_territory(conn, bw.id)
    await delete_territory(conn, de.id)
    with pytest.raises(NotFound):
        await get_territory(conn, de.id)
    with pytest.raises(NotFound):
        await get_territory_by_key(conn, "wikidata", "Q183")
    with pytest.raises(NotFound):
        await delete_territory(conn, de.id)
    again, created = await write_territory(conn, "rigour", "de", germany())
    assert created and again.id != de.id


@pytest.mark.asyncio
async def test_write_changes_only_the_given_fields(conn: AsyncConnection) -> None:
    await write_territory(
        conn,
        "rigour",
        "de",
        germany(population=83_000_000, status=Status.dissolved),
    )
    kept, _ = await write_territory(
        conn, "rigour", "de", TerritoryWrite(label="Deutschland")
    )
    assert kept.label == "Deutschland"
    assert kept.population == 83_000_000 and kept.status == Status.dissolved
    reset, _ = await write_territory(
        conn, "rigour", "de", TerritoryWrite(population=None, status=None)
    )
    assert reset.population is None and reset.status == Status.active
    assert reset.label == "Deutschland"
    with pytest.raises(InvalidWrite) as nulled:
        await write_territory(conn, "rigour", "de", TerritoryWrite(label=None))
    assert nulled.value.loc == ("body", "label")
    with pytest.raises(InvalidWrite) as missing:
        await write_territory(conn, "rigour", "fr", TerritoryWrite(label="France"))
    assert missing.value.loc == ("body", "level")


@pytest.mark.parametrize(
    ("namespace", "key", "parent", "level", "fits"),
    [
        ("wikidata", "Q1", None, Level.regional, False),
        ("wikidata", "Q1", ref("rigour", "de"), Level.regional, True),
        ("wikidata", "Q1", ref("wikidata", "Q2"), Level.municipal, True),
        ("rigour", "atlantis", None, Level.national, False),
        ("rigour", "fr", None, Level.national, True),
        ("wikidata", "Q1", ref("rigour", "de"), Level.national, True),
        ("wikidata", "Q1", ref("rigour", "de"), Level.municipal, True),
        ("wikidata", "Q1", ref("wikidata", "Q2"), Level.national, False),
    ],
    ids=[
        "no parent",
        "rigour parent",
        "rigour grandparent",
        "unknown to rigour",
        "root",
        "same level as parent",
        "level skipped",
        "above parent",
    ],
)
@pytest.mark.asyncio
async def test_every_territory_fits_its_place_in_the_hierarchy(
    conn: AsyncConnection,
    namespace: str,
    key: str,
    parent: RecordRef | None,
    level: Level,
    fits: bool,
) -> None:
    await write_territory(conn, "rigour", "de", germany())
    bw = germany(
        code=None,
        label="Baden-Württemberg",
        level=Level.regional,
        parent=ref("rigour", "de"),
    )
    await write_territory(conn, "wikidata", "Q2", bw)
    data = germany(code=None, label="X", level=level, parent=parent)
    if fits:
        await write_territory(conn, namespace, key, data)
        await conn.commit()
        with pytest.raises(InvalidWrite) as lowered:
            data = TerritoryWrite(level=Level.municipal)
            await write_territory(conn, "rigour", "de", data)
        assert lowered.value.loc == ("body", "level")
        await conn.rollback()
        with pytest.raises(InvalidWrite) as reset:
            await write_territory(conn, "wikidata", "Q2", TerritoryWrite(parent=None))
        assert reset.value.loc == ("body", "parent")
    else:
        with pytest.raises(InvalidWrite) as unfit:
            await write_territory(conn, namespace, key, data)
        assert unfit.value.loc == ("body", "parent")


@pytest.mark.asyncio
async def test_territories_below_and_expansion_walk_the_hierarchy(
    conn: AsyncConnection,
) -> None:
    chain = [("de", None), ("de-by", "de"), ("de-by-m", "de-by"), ("de-bw", "de")]
    ids: dict[str, int] = {}
    for code, parent in chain:
        data = TerritoryWrite(
            code=code,
            label=code,
            level=Level.national if parent is None else Level.regional,
            parent=None
            if parent is None
            else RecordRef(namespace="rigour", key=parent),
        )
        written, _ = await write_territory(conn, "rigour", code, data)
        ids[code] = written.id
    assert await territories_below(conn, ids["de"]) == {
        ids["de-by"],
        ids["de-by-m"],
        ids["de-bw"],
    }
    assert await territories_below(conn, ids["de-by-m"]) == set()
    below = await expand_territories(conn, [ids["de-by"]], TerritoryScope.below)
    assert below == {ids["de-by"], ids["de-by-m"]}
    chained = await expand_territories(conn, [ids["de-by"]], TerritoryScope.chain)
    assert chained == {ids["de"], ids["de-by"], ids["de-by-m"]}
    assert await expand_territories(conn, [], TerritoryScope.chain) == set()
