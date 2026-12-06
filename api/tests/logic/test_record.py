import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from cadre.exc import Conflict, NotFound
from cadre.logic.record import attach_record, records_for, resolve_ref
from cadre.shapes.common import RecordRef


@pytest.mark.asyncio
async def test_attach_is_idempotent_and_bumps_last_seen(session: AsyncSession) -> None:
    first = await attach_record(session, "territory", "rigour", "de", 1)
    first_seen, last_seen = first.first_seen, first.last_seen
    await session.commit()
    again = await attach_record(session, "territory", "rigour", "de", 1)
    assert again.first_seen == first_seen
    assert again.last_seen > last_seen


@pytest.mark.asyncio
async def test_record_attached_elsewhere_conflicts(session: AsyncSession) -> None:
    await attach_record(session, "territory", "rigour", "de", 1)
    with pytest.raises(Conflict) as info:
        await attach_record(session, "territory", "rigour", "de", 2, loc=("body",))
    assert info.value.loc == ("body",)
    await attach_record(session, "body", "rigour", "de", 2)


@pytest.mark.asyncio
async def test_resolve_ref_names_the_holder(session: AsyncSession) -> None:
    await attach_record(session, "territory", "rigour", "de", 7)
    assert (
        await resolve_ref(session, "territory", RecordRef(namespace="rigour", key="de"))
        == 7
    )
    with pytest.raises(NotFound):
        await resolve_ref(session, "territory", RecordRef(namespace="rigour", key="fr"))
    with pytest.raises(NotFound):
        await resolve_ref(session, "body", RecordRef(namespace="rigour", key="de"))


@pytest.mark.asyncio
async def test_records_for_groups_by_resource(session: AsyncSession) -> None:
    await attach_record(session, "territory", "rigour", "de", 1)
    await attach_record(session, "territory", "wikidata", "Q183", 1)
    await attach_record(session, "territory", "rigour", "fr", 2)
    await attach_record(session, "body", "rigour", "de", 1)
    records = await records_for(session, "territory", [1, 2, 3])
    assert [(r.namespace, r.key) for r in records[1]] == [
        ("rigour", "de"),
        ("wikidata", "Q183"),
    ]
    assert [r.key for r in records[2]] == ["fr"]
    assert records[3] == []
    assert await records_for(session, "territory", []) == {}
