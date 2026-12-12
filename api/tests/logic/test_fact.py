from collections.abc import Sequence
from typing import Any

import pytest
from sqlalchemy.ext.asyncio import AsyncConnection

from cadre.authz import Authz
from cadre.exc import CadreError, Forbidden, InvalidWrite, NotFound
from cadre.logic.account import create_account
from cadre.logic.fact import (
    clean_facts,
    facts_of,
    get_property,
    list_record_facts,
)
from cadre.logic.operation import Operation
from cadre.logic.person import write_person
from cadre.logic.retire import retire_facts, retire_record_facts
from cadre.logic.territory import get_territory_by_key, write_territory
from cadre.model import Account, AccountKind, Level, Rank, territory_table
from cadre.shapes.common import RecordRef
from cadre.shapes.fact import FactsRead, FactWrite
from cadre.shapes.person import PersonWrite
from cadre.shapes.territory import TerritoryWrite


def facts(**props: Sequence[str | dict[str, Any]]) -> dict[str, list[FactWrite]]:
    return {
        name: [
            FactWrite(value=v) if isinstance(v, str) else FactWrite(**v) for v in values
        ]
        for name, values in props.items()
    }


async def write(
    conn: AsyncConnection,
    op: Operation,
    namespace: str = "rigour",
    key: str = "de",
    **props: Sequence[str | dict[str, Any]],
) -> int:
    data = TerritoryWrite(
        label="Germany",
        level=Level.national,
        same_as=[RecordRef(namespace="wikidata", key="Q183")],
        facts=facts(**props),
    )
    territory, _ = await write_territory(conn, namespace, key, data, op)
    return territory.id


def values(read: FactsRead) -> dict[str, list[str]]:
    return {prop: [f.value for f in found] for prop, found in read.items()}


@pytest.mark.parametrize(
    ("resource", "prop", "sent", "value", "original"),
    [
        ("territory", "country", {"value": "Germany"}, "de", "Germany"),
        (
            "territory",
            "name",
            {"value": "  Baden  Württemberg "},
            "Baden Württemberg",
            "  Baden  Württemberg ",
        ),
        (
            "territory",
            "country",
            {"value": "de", "original_value": "Deutschland"},
            "de",
            "Deutschland",
        ),
        (
            "territory",
            "sourceUrl",
            {"value": "example.org"},
            "http://example.org/",
            "example.org",
        ),
        ("territory", "name", {"value": "Germany"}, "Germany", None),
        ("territory", "country", {"value": "de", "original_value": "de"}, "de", None),
        ("tenure", "startDate", {"value": "2019-5"}, "2019-05", "2019-5"),
        ("tenure", "endDate", {"value": "2019-05-03"}, "2019-05-03", None),
        ("person", "wikidataId", {"value": "q42"}, "Q42", "q42"),
    ],
)
def test_values_are_cleaned_and_keep_what_was_sent(
    resource: str, prop: str, sent: dict[str, Any], value: str, original: str | None
) -> None:
    (row,) = clean_facts(resource, facts(**{prop: [sent]}))
    assert row["value"] == value
    assert row["original_value"] == original
    assert row["rank"] == Rank.unsourced


@pytest.mark.parametrize(
    ("sent", "loc"),
    [
        ({"country": ["de", "Atlantis"]}, ("body", "facts", "country", 1)),
        ({"wikidataId": ["Q183", "foo"]}, ("body", "facts", "wikidataId", 1)),
        (
            {"name": [{"value": "Germany", "rank": "derived"}]},
            ("body", "facts", "name", 0),
        ),
    ],
    ids=["fails cleaning", "fails its format", "rank derived"],
)
@pytest.mark.asyncio
async def test_an_invalid_fact_rejects_the_write(
    conn: AsyncConnection,
    account: Account,
    sent: dict[str, list[Any]],
    loc: tuple[str | int, ...],
    op: Operation,
) -> None:
    data = TerritoryWrite(label="Germany", level=Level.national, facts=facts(**sent))
    with pytest.raises(InvalidWrite) as raised:
        await write_territory(conn, "rigour", "de", data, op)
    assert raised.value.loc == loc
    await conn.rollback()
    with pytest.raises(NotFound):
        await get_territory_by_key(conn, "rigour", "de")


@pytest.mark.parametrize(
    ("resource", "prop", "allowed"),
    [
        ("territory", "weakAlias", True),
        ("territory", "partOf", False),
        ("territory", "birthDate", False),
        ("body", "name", True),
        ("body", "capital", True),
        ("body", "birthDate", False),
        ("body", "parent", False),
        ("position", "inceptionDate", True),
        ("position", "holders", False),
        ("position", "country", False),
        ("position", "subnationalArea", False),
        ("person", "birthDate", True),
        ("person", "capital", False),
        ("tenure", "sourceUrl", True),
        ("tenure", "holder", False),
    ],
)
def test_properties_are_checked_per_resource(
    resource: str, prop: str, allowed: bool
) -> None:
    if allowed:
        assert get_property(resource, prop).name == prop
    else:
        with pytest.raises(InvalidWrite) as raised:
            get_property(resource, prop)
        assert raised.value.loc == ("body", "facts", prop)


@pytest.mark.asyncio
async def test_a_resent_claim_keeps_its_row_and_takes_the_new_support(
    conn: AsyncConnection,
    account: Account,
    op: Operation,
) -> None:
    other, _ = await create_account(
        conn, AccountKind.user, "other", None, ["data-viewer"]
    )
    territory_id = await write(conn, op, name=[{"value": "X", "rank": "web"}])
    await conn.commit()
    (first,) = (await facts_of(conn, "territory", territory_id))["name"]

    resent = {"value": "X", "rank": "authority", "origin": "manual"}
    resent["source_url"] = "https://a.de"
    await write(conn, op, name=[resent])
    await conn.commit()
    (refreshed,) = (await facts_of(conn, "territory", territory_id))["name"]
    assert refreshed.id == first.id and refreshed.created_at == first.created_at
    assert refreshed.updated_at > first.updated_at
    support = (refreshed.rank, refreshed.origin, refreshed.source_url)
    assert support == (Rank.authority, "manual", "https://a.de")

    await write(conn, op, name=[resent])
    await conn.commit()
    (bumped,) = (await facts_of(conn, "territory", territory_id))["name"]
    assert bumped.updated_at > refreshed.updated_at
    assert (bumped.rank, bumped.source_url) == (Rank.authority, "https://a.de")

    await write(conn, op, name=[{"value": "X", "lang": "deu"}])
    await write(conn, Operation(other, Authz(other), "test"), name=["X"])
    names = (await facts_of(conn, "territory", territory_id))["name"]
    assert len(names) == 3
    assert {f.author for f in names} == {account.id, other.id}


@pytest.mark.asyncio
async def test_writes_only_add_facts(
    conn: AsyncConnection, account: Account, op: Operation
) -> None:
    territory_id = await write(conn, op, name=["Germany"], alias=["BRD"])
    await write(conn, op, alias=["Deutschland"])
    await write(conn, op)
    read = await facts_of(conn, "territory", territory_id)
    assert values(read) == {"alias": ["BRD", "Deutschland"], "name": ["Germany"]}


@pytest.mark.parametrize(
    ("how", "left"),
    [
        ("id", {"alias": ["BRD", "Bund"]}),
        ("batch", {"alias": ["Bund"]}),
        ("record", {"alias": ["Bund"]}),
    ],
)
@pytest.mark.asyncio
async def test_facts_are_retired_by_id_batch_or_record(
    conn: AsyncConnection,
    account: Account,
    how: str,
    left: dict[str, list[str]],
    op: Operation,
) -> None:
    territory_id = await write(conn, op, name=["Germany"], alias=["BRD"])
    await write(conn, op, "wikidata", "Q183", alias=["Bund"])
    read = await facts_of(conn, "territory", territory_id)
    germany, brd = read["name"][0].id, read["alias"][0].id

    for _ in range(2):
        if how == "id":
            await retire_facts(conn, op, [germany], batch=False)
        elif how == "batch":
            await retire_facts(conn, op, [germany, brd])
        else:
            await retire_record_facts(conn, territory_table, "rigour", "de", op)

    assert values(await facts_of(conn, "territory", territory_id)) == left
    listed = await list_record_facts(
        conn, territory_table, "rigour", "de", include_deleted=True
    )
    assert listed["name"][0].deleted_at is not None
    assert await list_record_facts(conn, territory_table, "wikidata", "Q183") != {}


@pytest.mark.asyncio
async def test_an_unknown_id_fails_the_whole_batch(
    conn: AsyncConnection,
    account: Account,
    op: Operation,
) -> None:
    territory_id = await write(conn, op, name=["Germany"])
    (germany,) = (await facts_of(conn, "territory", territory_id))["name"]
    with pytest.raises(NotFound) as raised:
        await retire_facts(conn, op, [germany.id, 999])
    assert raised.value.loc == ("body", "ids", 1)
    assert values(await facts_of(conn, "territory", territory_id)) == {
        "name": ["Germany"]
    }


@pytest.mark.parametrize(
    ("caller_roles", "error"),
    [
        (["policy-editor"], Forbidden),
        (["data-editor"], Forbidden),
    ],
)
@pytest.mark.asyncio
async def test_retiring_needs_write_on_every_resource_of_the_batch(
    conn: AsyncConnection,
    account: Account,
    caller_roles: list[str],
    error: type[CadreError],
    op: Operation,
) -> None:
    territory_id = await write(conn, op, name=["Germany"])
    person = PersonWrite(label="Olaf Scholz", facts=facts(name=["Olaf Scholz"]))
    olaf, _ = await write_person(conn, "wikidata", "Q61053", person, op)
    (germany,) = (await facts_of(conn, "territory", territory_id))["name"]
    (scholz,) = (await facts_of(conn, "person", olaf.id))["name"]
    caller, _ = await create_account(
        conn, AccountKind.job, "caller", None, caller_roles
    )

    with pytest.raises(error):
        await retire_facts(
            conn, Operation(caller, Authz(caller), "test"), [scholz.id, germany.id]
        )
    assert values(await facts_of(conn, "territory", territory_id)) == {
        "name": ["Germany"]
    }
    assert values(await facts_of(conn, "person", olaf.id)) == {"name": ["Olaf Scholz"]}


@pytest.mark.asyncio
async def test_new_refreshed_and_retired_facts_move_changed_at_and_bumps_do_not(
    conn: AsyncConnection,
    account: Account,
    op: Operation,
) -> None:
    async def changed_at() -> object:
        await conn.commit()
        return (await get_territory_by_key(conn, "rigour", "de")).changed_at

    territory_id = await write(conn, op, name=["Germany"])
    created = await changed_at()
    await write(conn, op, name=["Germany"])
    assert await changed_at() == created
    cited = {"value": "Germany", "source_url": "https://a.de"}
    await write(conn, op, name=[cited])
    refreshed = await changed_at()
    assert refreshed != created
    await write(conn, op, name=[cited])
    assert await changed_at() == refreshed
    await write(conn, op, alias=["BRD"])
    added = await changed_at()
    assert added != refreshed
    (brd,) = (await facts_of(conn, "territory", territory_id))["alias"]
    await retire_facts(conn, op, [brd.id])
    assert await changed_at() != added


@pytest.mark.asyncio
async def test_reads_group_live_facts_across_records(
    conn: AsyncConnection,
    account: Account,
    op: Operation,
) -> None:
    territory_id = await write(conn, op, name=["Germany"], alias=["BRD"])
    await write(conn, op, "wikidata", "Q183", alias=["Bund"], country=["de"])
    await retire_record_facts(conn, territory_table, "rigour", "de", op)
    await write(conn, op, alias=["Deutschland"])
    read = await facts_of(conn, "territory", territory_id)
    assert values(read) == {"alias": ["Bund", "Deutschland"], "country": ["de"]}
    assert [(f.namespace, f.key) for f in read["alias"]] == [
        ("wikidata", "Q183"),
        ("rigour", "de"),
    ]
