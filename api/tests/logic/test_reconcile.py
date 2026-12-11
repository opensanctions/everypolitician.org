import pytest
import pytest_asyncio
from sqlalchemy import func, insert, select, text, update
from sqlalchemy.ext.asyncio import AsyncConnection

from cadre.exc import InvalidWrite, NotFound
from cadre.logic.body import get_body_by_key, write_body
from cadre.logic.fact import facts_of
from cadre.logic.operation import Operation
from cadre.logic.person import (
    delete_person,
    get_person_by_key,
    merge_persons,
    reconcile_persons,
    write_person,
)
from cadre.logic.position import (
    get_position_by_key,
    reconcile_positions,
    write_position,
)
from cadre.logic.reconcile import (
    fold,
    index_person,
    reconcile,
    reindex_stale,
    tsquery,
)
from cadre.logic.retire import retire_facts, retire_record_facts
from cadre.logic.tenure import delete_tenure, get_tenure_by_key, write_tenure
from cadre.logic.territory import (
    get_territory_by_key,
    reconcile_territories,
    write_territory,
)
from cadre.logic.types import (
    delete_body_type,
    reconcile_position_types,
    write_body_type,
    write_position_type,
)
from cadre.model import (
    Account,
    Level,
    Role,
    position_table,
    reconcile_table,
    territory_table,
)
from cadre.shapes.body import BodyWrite
from cadre.shapes.common import RecordRef
from cadre.shapes.fact import FactWrite
from cadre.shapes.person import PersonWrite
from cadre.shapes.position import PositionWrite
from cadre.shapes.reconcile import (
    CodedReconcileQuery,
    Match,
    ReconcileQuery,
    TerritoryScope,
)
from cadre.shapes.tenure import TenureWrite
from cadre.shapes.territory import TerritoryWrite
from cadre.shapes.types import BodyTypeWrite, PositionTypeWrite


def ref(namespace: str, key: str) -> RecordRef:
    return RecordRef(namespace=namespace, key=key)


def names(*values: str) -> list[FactWrite]:
    return [FactWrite(value=v) for v in values]


class Row:
    def __init__(
        self, lexemes: list[str], territory_ids: list[int], adjacent: list[str]
    ):
        self.lexemes = set(lexemes)
        self.territory_ids = territory_ids
        self.adjacent = adjacent


async def index_row(conn: AsyncConnection, resource: str, key: str) -> Row | None:
    table = reconcile_table
    stmt = select(
        func.tsvector_to_array(table.c.text), table.c.territory_ids, table.c.adjacent
    ).where(table.c.resource == resource, table.c.key == key)
    row = (await conn.execute(stmt)).one_or_none()
    return None if row is None else Row(*row)


async def person_id(conn: AsyncConnection, key: str) -> int:
    return (await get_person_by_key(conn, "wikidata", key)).id


async def position_id(conn: AsyncConnection, key: str) -> int:
    return (await get_position_by_key(conn, "wikidata", key)).id


async def territory_id(conn: AsyncConnection, namespace: str, key: str) -> int:
    return (await get_territory_by_key(conn, namespace, key)).id


async def person_keys(conn: AsyncConnection, query: ReconcileQuery) -> list[str]:
    hits, _ = await reconcile_persons(conn, query)
    return [r.key for hit in hits for r in hit.records if r.namespace == "wikidata"]


async def position_keys(conn: AsyncConnection, query: ReconcileQuery) -> list[str]:
    hits, _ = await reconcile_positions(conn, query)
    return [r.key for hit in hits for r in hit.records if r.namespace == "wikidata"]


@pytest_asyncio.fixture
async def world(conn: AsyncConnection, op: Operation) -> None:
    """Germany > Bavaria > Munich, a council, three positions, their holders."""
    for namespace, key, territory in [
        (
            "rigour",
            "de",
            TerritoryWrite(code="de", label="Germany", level=Level.national),
        ),
        (
            "rigour",
            "de-by",
            TerritoryWrite(
                code="de-by",
                label="Bavaria",
                level=Level.regional,
                parent=ref("rigour", "de"),
            ),
        ),
        (
            "wikidata",
            "Q1726",
            TerritoryWrite(
                label="Munich", level=Level.municipal, parent=ref("rigour", "de-by")
            ),
        ),
    ]:
        await write_territory(conn, namespace, key, territory, op)
    await write_body_type(conn, "legislature", BodyTypeWrite(label="Legislature"), op)
    for code, label in [
        ("government.head", "Head of government"),
        ("legislature.member", "Member of legislature"),
    ]:
        kind = PositionTypeWrite(role=Role.member, label=label, examples=["Bundestag"])
        await write_position_type(conn, code, kind, op)
    council = BodyWrite(
        label="Munich City Council",
        territory=ref("wikidata", "Q1726"),
        body_type_code="legislature",
        facts={"weakAlias": names("Rathaus"), "abbreviation": names("MCC")},
    )
    await write_body(conn, "wikidata", "Q100", council, op)
    for key, position in [
        (
            "Q1",
            PositionWrite(
                label="Chancellor",
                territory=ref("rigour", "de"),
                position_type_code="government.head",
            ),
        ),
        (
            "Q2",
            PositionWrite(
                label="Minister-President of Bavaria",
                territory=ref("rigour", "de-by"),
                position_type_code="government.head",
            ),
        ),
        (
            "Q3",
            PositionWrite(
                label="Mayor of Munich",
                territory=ref("wikidata", "Q1726"),
                body=ref("wikidata", "Q100"),
            ),
        ),
    ]:
        await write_position(conn, "wikidata", key, position, op)
    for key, label, aliases, previous in [
        ("Q10", "Olaf Scholz", ["Scholzomat"], []),
        ("Q11", "Markus Söder", [], ["Markus Huber"]),
        ("Q12", "Dieter Reiter", [], []),
    ]:
        facts = {
            "name": names(label),
            "alias": names(*aliases),
            "previousName": names(*previous),
        }
        person = PersonWrite(facts=facts)
        await write_person(conn, "wikidata", key, person, op)
    for key, holder, held in [
        ("T1", "Q10", "Q1"),
        ("T2", "Q11", "Q2"),
        ("T3", "Q12", "Q3"),
    ]:
        term = TenureWrite(
            person=ref("wikidata", holder), position=ref("wikidata", held)
        )
        await write_tenure(conn, "test", key, term, op)


@pytest.mark.parametrize(
    ("text", "tokens"),
    [
        ("Müller-Lüdenscheid, Dr. Jürgen", ["muller", "ludenscheid", "dr", "jurgen"]),
        ("Зеленський", ["zelensky"]),
        ("Straße", ["strasse"]),
        ("Q42", ["q42"]),
        ("de-bw", ["de", "bw"]),
        ("government.head", ["government", "head"]),
        ("legislature_member", ["legislature", "member"]),
        ("", []),
    ],
    ids=[
        "umlauts",
        "cyrillic",
        "sharp s",
        "key",
        "code",
        "dotted",
        "underscored",
        "empty",
    ],
)
def test_fold_casefolds_strips_punctuation_and_transliterates(
    text: str, tokens: list[str]
) -> None:
    assert fold(text) == tokens


def test_tsquery_prefixes_every_token_and_joins_by_match() -> None:
    assert tsquery(["olaf", "scholz", "olaf"], Match.any) == "olaf:* | scholz:*"
    assert tsquery(["olaf", "scholz"], Match.all) == "olaf:* & scholz:*"


@pytest.mark.asyncio
async def test_write_indexes_the_resource_inline(
    conn: AsyncConnection, world: None
) -> None:
    de = await territory_id(conn, "rigour", "de")
    by = await territory_id(conn, "rigour", "de-by")
    munich = await territory_id(conn, "wikidata", "Q1726")
    chancellor = await position_id(conn, "Q1")
    mayor = await position_id(conn, "Q3")
    council = (await get_body_by_key(conn, "wikidata", "Q100")).id

    scholz = await index_row(conn, "person", str(await person_id(conn, "Q10")))
    assert scholz is not None
    assert {"olaf", "scholz", "scholzomat", "q10", "chancellor"} <= scholz.lexemes
    assert scholz.territory_ids == [de]
    assert scholz.adjacent == [f"position:{chancellor}"]

    row = await index_row(conn, "position", str(mayor))
    assert row is not None
    assert {"mayor", "munich", "q3", "city", "council"} <= row.lexemes
    assert row.territory_ids == [munich]
    assert row.adjacent == [f"body:{council}"]
    row = await index_row(conn, "position", str(chancellor))
    assert row is not None
    assert row.adjacent == ["position_type:government.head"]

    row = await index_row(conn, "body", str(council))
    assert row is not None
    assert {"munich", "council", "q100", "legislature"} <= row.lexemes
    assert {"rathaus", "mcc"} <= row.lexemes
    assert row.territory_ids == [munich]
    assert row.adjacent == ["body_type:legislature"]
    soder = await index_row(conn, "person", str(await person_id(conn, "Q11")))
    assert soder is not None and "huber" in soder.lexemes

    row = await index_row(conn, "territory", str(munich))
    assert row is not None
    assert {"munich", "q1726", "bavaria"} <= row.lexemes
    assert row.territory_ids == [munich]
    assert row.adjacent == [f"territory:{by}"]
    row = await index_row(conn, "territory", str(by))
    assert row is not None
    assert {"bavaria", "de", "by", "germany"} <= row.lexemes

    row = await index_row(conn, "body_type", "legislature")
    assert row is not None
    assert row.lexemes == {"legislature"}
    assert row.territory_ids == [] and row.adjacent == []
    row = await index_row(conn, "position_type", "government.head")
    assert row is not None
    assert {"government", "head", "of", "bundestag"} <= row.lexemes
    assert "chancellor" not in row.lexemes


@pytest.mark.asyncio
async def test_any_token_matches_by_prefix_unless_match_all(
    conn: AsyncConnection, world: None
) -> None:
    assert await person_keys(conn, ReconcileQuery(names=["Olaf Sch"])) == ["Q10"]
    assert await person_keys(conn, ReconcileQuery(names=["Olaf Merz"])) == ["Q10"]
    query = ReconcileQuery(names=["Olaf Merz"], match=Match.all)
    assert await person_keys(conn, query) == []
    query = ReconcileQuery(names=["Olaf", "Scholz"], match=Match.all)
    assert await person_keys(conn, query) == ["Q10"]


@pytest.mark.asyncio
async def test_record_keys_and_codes_match_as_names(
    conn: AsyncConnection, world: None
) -> None:
    assert await person_keys(conn, ReconcileQuery(names=["Q10"])) == ["Q10"]
    hits, total = await reconcile_position_types(
        conn, CodedReconcileQuery(names=["government.head"], match=Match.all)
    )
    assert [h.code for h in hits] == ["government.head"] and total == 1


@pytest.mark.parametrize("other", ["alias", "weakAlias", "previousName"])
@pytest.mark.asyncio
async def test_names_outrank_other_names_which_outrank_adjacent_labels(
    conn: AsyncConnection,
    world: None,
    account: Account,
    other: str,
    op: Operation,
) -> None:
    named = PersonWrite(facts={"name": names("Chancellor Jones")})
    await write_person(conn, "wikidata", "Q20", named, op)
    aliased = PersonWrite(facts={"name": names("Jones"), other: names("Chancellor")})
    await write_person(conn, "wikidata", "Q21", aliased, op)
    hits, _ = await reconcile_persons(conn, ReconcileQuery(names=["Chancellor"]))
    assert [h.label for h in hits] == ["Chancellor Jones", "Jones", "Olaf Scholz"]
    assert hits[0].score > hits[1].score > hits[2].score > 0
    minister = PositionTypeWrite(role=Role.member, label="Minister")
    await write_position_type(conn, "government.minister", minister, op)
    head = PositionTypeWrite(label="Head of government")
    await write_position_type(conn, "government.head", head, op)
    types, _ = await reconcile_position_types(
        conn, CodedReconcileQuery(names=["Minister-President"])
    )
    assert [t.code for t in types] == ["government.head", "government.minister"]


@pytest.mark.asyncio
async def test_adjacent_refs_boost_the_rank(
    conn: AsyncConnection,
    world: None,
    account: Account,
    op: Operation,
) -> None:
    double = PersonWrite(facts={"name": names("Olaf Scholz")})
    await write_person(conn, "wikidata", "Q13", double, op)
    chancellor = await position_id(conn, "Q1")
    plain, _ = await reconcile_persons(conn, ReconcileQuery(names=["Olaf"]))
    assert {h.score for h in plain} == {plain[0].score}
    boosted, _ = await reconcile_persons(
        conn, ReconcileQuery(names=["Olaf"], adjacent=[f"position:{chancellor}"])
    )
    assert [h.label for h in boosted] == ["Olaf Scholz", "Olaf Scholz"]
    assert boosted[0].id == await person_id(conn, "Q10")
    assert boosted[0].score == 2 * boosted[1].score
    query = ReconcileQuery(
        names=["Chancellor", "Mayor"], adjacent=["position_type:government.head"]
    )
    assert await position_keys(conn, query) == ["Q1", "Q3"]
    council = (await get_body_by_key(conn, "wikidata", "Q100")).id
    query = ReconcileQuery(names=["Chancellor", "Mayor"], adjacent=[f"body:{council}"])
    assert await position_keys(conn, query) == ["Q3", "Q1"]


@pytest.mark.parametrize(
    ("territory", "scope", "positions", "persons"),
    [
        ("Q1726", TerritoryScope.below, ["Q3"], ["Q12"]),
        ("Q1726", TerritoryScope.chain, ["Q1", "Q2", "Q3"], ["Q10", "Q11", "Q12"]),
        ("de-by", TerritoryScope.below, ["Q2", "Q3"], ["Q11", "Q12"]),
        ("de-by", TerritoryScope.chain, ["Q1", "Q2", "Q3"], ["Q10", "Q11", "Q12"]),
        ("de", TerritoryScope.below, ["Q1", "Q2", "Q3"], ["Q10", "Q11", "Q12"]),
    ],
    ids=["munich below", "munich chain", "bavaria below", "bavaria chain", "germany"],
)
@pytest.mark.asyncio
async def test_territory_filter_expands_below_or_along_the_chain(
    conn: AsyncConnection,
    world: None,
    territory: str,
    scope: TerritoryScope,
    positions: list[str],
    persons: list[str],
) -> None:
    namespace = "wikidata" if territory.startswith("Q") else "rigour"
    scoped = [await territory_id(conn, namespace, territory)]
    query = ReconcileQuery(
        names=["Chancellor", "Minister", "Mayor"],
        territory=scoped,
        territory_scope=scope,
    )
    assert sorted(await position_keys(conn, query)) == positions
    query = ReconcileQuery(
        names=["Scholz", "Söder", "Reiter"], territory=scoped, territory_scope=scope
    )
    assert sorted(await person_keys(conn, query)) == persons


@pytest.mark.asyncio
async def test_rows_without_territories_pass_the_filter(
    conn: AsyncConnection,
    world: None,
    account: Account,
    op: Operation,
) -> None:
    merkel = PersonWrite(facts={"name": names("Angela Merkel")})
    await write_person(conn, "wikidata", "Q14", merkel, op)
    munich = await territory_id(conn, "wikidata", "Q1726")
    query = ReconcileQuery(names=["Merkel"], territory=[munich])
    assert await person_keys(conn, query) == ["Q14"]
    de = await territory_id(conn, "rigour", "de")
    hits, _ = await reconcile_territories(
        conn, ReconcileQuery(names=["Munich"], territory=[de])
    )
    assert [h.label for h in hits] == ["Munich"]


@pytest.mark.asyncio
async def test_like_searches_a_rows_own_names_and_excludes_it(
    conn: AsyncConnection,
    world: None,
    account: Account,
    op: Operation,
) -> None:
    double = PersonWrite(facts={"name": names("Olaf Scholz")})
    await write_person(conn, "wikidata", "Q15", double, op)
    held = PersonWrite(facts={"name": names("Olaf Scholz")})
    await write_person(conn, "wikidata", "Q16", held, op)
    term = TenureWrite(person=ref("wikidata", "Q16"), position=ref("wikidata", "Q1"))
    await write_tenure(conn, "test", "T16", term, op)
    query = ReconcileQuery(like=ref("wikidata", "Q10"))
    assert await person_keys(conn, query) == ["Q16", "Q15"]
    hits, _ = await reconcile_position_types(
        conn, CodedReconcileQuery(like="government.head")
    )
    assert [h.code for h in hits] == ["legislature.member"]
    with pytest.raises(NotFound) as raised:
        await reconcile_persons(conn, ReconcileQuery(like=ref("wikidata", "Q99")))
    assert raised.value.loc == ("body", "like")
    with pytest.raises(NotFound) as raised:
        await reconcile_position_types(conn, CodedReconcileQuery(like="nothing"))
    assert raised.value.loc == ("body", "like")


@pytest.mark.asyncio
async def test_results_page_by_score_with_a_total(
    conn: AsyncConnection,
    world: None,
    account: Account,
    op: Operation,
) -> None:
    for key in ("Q22", "Q23"):
        double = PersonWrite(facts={"name": names("Olaf Scholz")})
        await write_person(conn, "wikidata", key, double, op)
    first, total = await reconcile_persons(
        conn, ReconcileQuery(names=["Scholz"], limit=1)
    )
    assert total == 3 and len(first) == 1
    rest, total = await reconcile_persons(
        conn, ReconcileQuery(names=["Scholz"], limit=5, offset=1)
    )
    assert total == 3 and len(rest) == 2
    assert [h.id for h in first + rest] == sorted(h.id for h in first + rest)
    beyond, total = await reconcile_persons(
        conn, ReconcileQuery(names=["Scholz"], offset=3)
    )
    assert total == 3 and beyond == []


@pytest.mark.asyncio
async def test_a_query_needs_names_or_like(conn: AsyncConnection, world: None) -> None:
    with pytest.raises(InvalidWrite) as raised:
        await reconcile(conn, "person", [], limit=10, offset=0)
    assert raised.value.loc == ("body", "names")
    with pytest.raises(InvalidWrite):
        await reconcile_persons(conn, ReconcileQuery(names=["", "  "]))


@pytest.mark.asyncio
async def test_merge_drops_the_loser_and_reindexes_the_survivor(
    conn: AsyncConnection,
    world: None,
    account: Account,
    op: Operation,
) -> None:
    double = PersonWrite(facts={"name": names("O. Scholz")})
    await write_person(conn, "wikidata", "Q15", double, op)
    loser = await person_id(conn, "Q15")
    survivor = await merge_persons(
        conn, [ref("wikidata", "Q10"), ref("wikidata", "Q15")], op
    )
    assert await index_row(conn, "person", str(loser)) is None
    row = await index_row(conn, "person", str(survivor.id))
    assert row is not None
    assert {"olaf", "o", "scholz", "q10", "q15"} <= row.lexemes
    ids = {await person_id(conn, "Q11"), await person_id(conn, "Q12")}
    data = PersonWrite(
        facts={"name": names("Markus")}, same_as=[ref("wikidata", "Q11")]
    )
    merged, _ = await write_person(conn, "wikidata", "Q12", data, op)
    (loser,) = ids - {merged.id}
    assert await index_row(conn, "person", str(loser)) is None
    row = await index_row(conn, "person", str(merged.id))
    assert row is not None
    assert {"markus", "soder", "dieter", "reiter"} <= row.lexemes


@pytest.mark.asyncio
async def test_delete_drops_the_row(
    conn: AsyncConnection,
    world: None,
    account: Account,
    op: Operation,
) -> None:
    alone = PersonWrite(facts={"name": names("Angela Merkel")})
    await write_person(conn, "wikidata", "Q14", alone, op)
    merkel = await person_id(conn, "Q14")
    await delete_person(conn, merkel, op)
    assert await index_row(conn, "person", str(merkel)) is None
    await write_body_type(conn, "party", BodyTypeWrite(label="Party"), op)
    assert await index_row(conn, "body_type", "party") is not None
    await delete_body_type(conn, "party", op)
    assert await index_row(conn, "body_type", "party") is None


@pytest.mark.asyncio
async def test_retiring_facts_reindexes_the_resource(
    conn: AsyncConnection,
    world: None,
    account: Account,
    op: Operation,
) -> None:
    scholz = await person_id(conn, "Q10")
    (alias,) = (await facts_of(conn, "person", scholz))["alias"]
    await retire_facts(conn, op, [alias.id])
    row = await index_row(conn, "person", str(scholz))
    assert row is not None and "scholzomat" not in row.lexemes
    de = await territory_id(conn, "rigour", "de")
    data = TerritoryWrite(facts={"alias": names("Deutschland")})
    await write_territory(conn, "rigour", "de", data, op)
    row = await index_row(conn, "territory", str(de))
    assert row is not None and "deutschland" in row.lexemes
    await retire_record_facts(conn, territory_table, "rigour", "de", op)
    row = await index_row(conn, "territory", str(de))
    assert row is not None and "deutschland" not in row.lexemes


@pytest.mark.asyncio
async def test_tenure_writes_reindex_the_persons_concerned(
    conn: AsyncConnection,
    world: None,
    account: Account,
    op: Operation,
) -> None:
    alone = PersonWrite(facts={"name": names("Angela Merkel")})
    await write_person(conn, "wikidata", "Q14", alone, op)
    merkel, soder = await person_id(conn, "Q14"), await person_id(conn, "Q11")
    mayor, premier = await position_id(conn, "Q3"), await position_id(conn, "Q2")
    munich = await territory_id(conn, "wikidata", "Q1726")
    term = TenureWrite(person=ref("wikidata", "Q14"), position=ref("wikidata", "Q3"))
    await write_tenure(conn, "test", "T14", term, op)
    row = await index_row(conn, "person", str(merkel))
    assert row is not None
    assert row.territory_ids == [munich] and row.adjacent == [f"position:{mayor}"]
    assert "mayor" in row.lexemes
    moved = TenureWrite(person=ref("wikidata", "Q11"))
    await write_tenure(conn, "test", "T14", moved, op)
    row = await index_row(conn, "person", str(merkel))
    assert row is not None and row.adjacent == [] and row.territory_ids == []
    row = await index_row(conn, "person", str(soder))
    assert row is not None
    assert row.adjacent == [f"position:{premier}", f"position:{mayor}"]
    await delete_tenure(conn, (await get_tenure_by_key(conn, "test", "T14")).id, op)
    row = await index_row(conn, "person", str(soder))
    assert row is not None and row.adjacent == [f"position:{premier}"]


@pytest.mark.asyncio
async def test_sweep_indexes_missing_and_changed_rows_and_counts_them(
    conn: AsyncConnection, world: None
) -> None:
    await conn.commit()
    scholz = await person_id(conn, "Q10")
    chancellor = await position_id(conn, "Q1")
    await conn.execute(
        reconcile_table.delete().where(
            reconcile_table.c.resource == "person", reconcile_table.c.key == str(scholz)
        )
    )
    await conn.execute(
        update(position_table)
        .where(position_table.c.id == chancellor)
        .values(label="Federal Chancellor", changed_at=func.now())
    )
    await conn.commit()
    assert await reindex_stale(conn) == 3
    row = await index_row(conn, "person", str(scholz))
    assert row is not None and "federal" in row.lexemes
    row = await index_row(conn, "position_type", "government.head")
    assert row is not None and "federal" in row.lexemes
    await conn.commit()
    assert await reindex_stale(conn) == 0


@pytest.mark.asyncio
async def test_sweep_refreshes_neighbours(
    conn: AsyncConnection,
    world: None,
    account: Account,
    op: Operation,
) -> None:
    """Each step is its own transaction, as each request is: a row only trails a
    neighbour written after it."""
    await conn.commit()
    await write_body(conn, "wikidata", "Q100", BodyWrite(label="Stadtrat"), op)
    await conn.commit()
    await write_position(
        conn, "wikidata", "Q1", PositionWrite(label="Bundeskanzler"), op
    )
    await write_body_type(conn, "legislature", BodyTypeWrite(label="Parliament"), op)
    head = PositionTypeWrite(label="Regierungschef")
    await write_position_type(conn, "government.head", head, op)
    await write_territory(conn, "rigour", "de-by", TerritoryWrite(label="Bayern"), op)
    new = PositionWrite(label="Munich Treasurer", territory=ref("wikidata", "Q1726"))
    new.body = ref("wikidata", "Q100")
    await write_position(conn, "wikidata", "Q4", new, op)
    await conn.commit()
    await reindex_stale(conn)
    scholz = await index_row(conn, "person", str(await person_id(conn, "Q10")))
    assert scholz is not None and "bundeskanzler" in scholz.lexemes
    mayor = await index_row(conn, "position", str(await position_id(conn, "Q3")))
    assert mayor is not None and "stadtrat" in mayor.lexemes
    premier = await index_row(conn, "position", str(await position_id(conn, "Q2")))
    assert premier is not None and "regierungschef" in premier.lexemes
    head_type = await index_row(conn, "position_type", "government.head")
    assert head_type is not None
    assert {"bundeskanzler", "minister", "president", "bavaria"} <= head_type.lexemes
    legislature = await index_row(conn, "body_type", "legislature")
    assert legislature is not None and "stadtrat" in legislature.lexemes
    council = await index_row(
        conn, "body", str((await get_body_by_key(conn, "wikidata", "Q100")).id)
    )
    assert council is not None
    assert {"parliament", "treasurer"} <= council.lexemes
    assert f"position:{await position_id(conn, 'Q4')}" in council.adjacent
    munich = await index_row(
        conn, "territory", str(await territory_id(conn, "wikidata", "Q1726"))
    )
    assert munich is not None and "bayern" in munich.lexemes


@pytest.mark.asyncio
async def test_stale_calls_on_a_tombstone_or_missing_resource_remove_the_row(
    conn: AsyncConnection, world: None
) -> None:
    await conn.execute(
        insert(reconcile_table).values(
            resource="person",
            key="999",
            text=text("to_tsvector('simple', 'ghost')"),
            territory_ids=[],
            adjacent=[],
        )
    )
    await index_person(conn, 999)
    assert await index_row(conn, "person", "999") is None
