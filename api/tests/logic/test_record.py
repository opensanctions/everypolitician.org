import pytest
from sqlalchemy.ext.asyncio import AsyncConnection

from cadre.exc import Conflict, NotFound
from cadre.logic.record import attach_record, records_for, resolve_ref
from cadre.shapes.common import RecordRef


@pytest.mark.asyncio
async def test_attach_is_idempotent_and_bumps_updated_at(
    conn: AsyncConnection,
) -> None:
    first, added = await attach_record(conn, "territory", "rigour", "de", 1)
    assert added
    await conn.commit()
    again, added = await attach_record(conn, "territory", "rigour", "de", 1)
    assert not added
    assert again.created_at == first.created_at
    assert again.updated_at > first.updated_at


@pytest.mark.asyncio
async def test_record_attached_elsewhere_conflicts(conn: AsyncConnection) -> None:
    await attach_record(conn, "territory", "rigour", "de", 1)
    with pytest.raises(Conflict) as info:
        await attach_record(conn, "territory", "rigour", "de", 2, loc=("body",))
    assert info.value.loc == ("body",)
    await attach_record(conn, "body", "rigour", "de", 2)


@pytest.mark.asyncio
async def test_resolve_ref_names_the_holder(conn: AsyncConnection) -> None:
    await attach_record(conn, "territory", "rigour", "de", 7)
    assert (
        await resolve_ref(conn, "territory", RecordRef(namespace="rigour", key="de"))
        == 7
    )
    with pytest.raises(NotFound):
        await resolve_ref(conn, "territory", RecordRef(namespace="rigour", key="fr"))
    with pytest.raises(NotFound):
        await resolve_ref(conn, "body", RecordRef(namespace="rigour", key="de"))


@pytest.mark.asyncio
async def test_records_for_groups_by_resource(conn: AsyncConnection) -> None:
    await attach_record(conn, "territory", "rigour", "de", 1)
    await attach_record(conn, "territory", "wikidata", "Q183", 1)
    await attach_record(conn, "territory", "rigour", "fr", 2)
    await attach_record(conn, "body", "rigour", "de", 1)
    records = await records_for(conn, "territory", [1, 2, 3])
    assert [(r.namespace, r.key) for r in records[1]] == [
        ("rigour", "de"),
        ("wikidata", "Q183"),
    ]
    assert [r.key for r in records[2]] == ["fr"]
    assert records[3] == []
    assert await records_for(conn, "territory", []) == {}
