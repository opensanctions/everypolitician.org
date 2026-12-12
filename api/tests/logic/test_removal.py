from collections.abc import Awaitable, Callable
from datetime import date

import pytest
import pytest_asyncio
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncConnection

from cadre.exc import Conflict, InvalidWrite
from cadre.logic.operation import Operation
from cadre.logic.person import (
    delete_person,
    get_person,
    merge_persons,
    read_person,
    repick_persons,
    write_person,
)
from cadre.logic.position import write_position
from cadre.logic.regime import write_rule
from cadre.logic.removal import (
    refresh_person_statuses,
    release_person,
    restrict_person,
    suppress_person,
)
from cadre.logic.retire import retire_facts, retire_record_facts
from cadre.logic.tenure import live_tenure_ids_of_person, write_tenure
from cadre.logic.territory import write_territory
from cadre.model import (
    Account,
    Level,
    Person,
    PersonStatus,
    Scope,
    fact_table,
    person_table,
    reconcile_table,
)
from cadre.shapes.common import RecordRef
from cadre.shapes.fact import FactWrite
from cadre.shapes.person import PersonWrite
from cadre.shapes.position import PositionWrite
from cadre.shapes.regime import RuleLink, RuleWrite
from cadre.shapes.tenure import TenureWrite
from cadre.shapes.territory import TerritoryWrite

ACTIVE, LAPSED, RESTRICTED, SUPPRESSED = PersonStatus
# The chancellor's tenure ends on 2020-05-03 and is retained for ten days.
HELD = date(2020, 5, 10)
LAPSED_ON = date(2020, 5, 14)
GRACE_ENDS = date(2020, 11, 13)


def ref(namespace: str, key: str) -> RecordRef:
    return RecordRef(namespace=namespace, key=key)


def facts(**props: str) -> dict[str, list[FactWrite]]:
    return {prop: [FactWrite(value=value)] for prop, value in props.items()}


@pytest_asyncio.fixture
async def olaf(conn: AsyncConnection, seeded: None, op: Operation) -> Person:
    """A person whose one tenure as chancellor ended on 2020-05-03."""
    de = TerritoryWrite(code="de", label="Germany", level=Level.national)
    await write_territory(conn, "rigour", "de", de, op)
    kept = RuleWrite(
        regime_code="A",
        label="A-3",
        levels=[Level.national],
        scope=Scope.domestic,
        after_office_minimum=0,
        max_retention=10,
        position_types=[RuleLink(type="government.head")],
    )
    await write_rule(conn, "A-3", kept, op)
    for key in ("Q1", "Q2"):
        position = PositionWrite(
            label=key,
            territory=ref("rigour", "de"),
            position_type_code="government.head",
        )
        await write_position(conn, "wikidata", key, position, op)
    data = PersonWrite(facts=facts(name="Olaf Scholz", birthDate="1958-06-14"))
    person, _ = await write_person(conn, "wikidata", "Q10", data, op)
    await hold(conn, op, "T1", "Q1", endDate="2020-05-03")
    await conn.commit()
    return person


async def hold(
    conn: AsyncConnection,
    op: Operation,
    key: str,
    position: str,
    **dates: str,
) -> None:
    held = TenureWrite(
        person=ref("wikidata", "Q10"),
        position=ref("wikidata", position),
        facts=facts(**dates),
    )
    await write_tenure(conn, "test", key, held, op)


async def person_fact_rows(conn: AsyncConnection) -> int:
    stmt = select(func.count()).where(fact_table.c.resource == "person")
    return await conn.scalar(stmt) or 0


async def indexed(conn: AsyncConnection, person: Person) -> bool:
    stmt = select(reconcile_table.c.key).where(
        reconcile_table.c.resource == "person",
        reconcile_table.c.key == str(person.id),
    )
    return (await conn.execute(stmt)).first() is not None


@pytest.mark.parametrize(
    ("as_of", "status"),
    [(HELD, ACTIVE), (LAPSED_ON, LAPSED), (GRACE_ENDS, LAPSED)],
    ids=["retained", "past retention", "past the grace period"],
)
@pytest.mark.asyncio
async def test_the_sweep_sets_the_status_exposure_gives(
    conn: AsyncConnection, olaf: Person, as_of: date, status: PersonStatus
) -> None:
    await refresh_person_statuses(conn, as_of)
    assert (await get_person(conn, olaf.id)).status == status


@pytest.mark.asyncio
async def test_a_person_lapsed_for_the_grace_period_is_slimmed_to_records_and_tenures(
    conn: AsyncConnection,
    olaf: Person,
    account: Account,
    op: Operation,
) -> None:
    other = PersonWrite(label="X")
    alias = (await write_person(conn, "zavod", "x", other, op))[0]
    await merge_persons(conn, [ref("wikidata", "Q10"), ref("zavod", "x")], op)
    name = (await read_person(conn, olaf)).facts["name"]
    await retire_facts(conn, op, [f.id for f in name])
    assert alias.id > olaf.id

    assert await refresh_person_statuses(conn, GRACE_ENDS.replace(day=12)) == (1, 0)
    kept = await get_person(conn, olaf.id)
    assert kept.label == "Olaf Scholz" and await person_fact_rows(conn) > 0

    assert await refresh_person_statuses(conn, GRACE_ENDS) == (0, 1)
    slim = await read_person(conn, await get_person(conn, olaf.id))
    assert (slim.label, slim.birth_date, slim.facts) == (None, "1958-06-14", {})
    assert {(r.namespace, r.key) for r in slim.records} >= {
        ("wikidata", "Q10"),
        ("zavod", "x"),
    }
    assert len(await live_tenure_ids_of_person(conn, olaf.id)) == 1
    assert not await indexed(conn, olaf)

    await write_person(conn, "wikidata", "Q10", PersonWrite(facts=facts(name="O")), op)
    await repick_persons(conn)
    assert (await get_person(conn, olaf.id)).birth_date == "1958-06-14"
    assert await refresh_person_statuses(conn, GRACE_ENDS) == (0, 1)
    assert await person_fact_rows(conn) == 0


@pytest.mark.asyncio
async def test_a_new_office_makes_a_slimmed_person_active_again(
    conn: AsyncConnection,
    olaf: Person,
    account: Account,
    op: Operation,
) -> None:
    await refresh_person_statuses(conn, GRACE_ENDS)
    await hold(conn, op, "T2", "Q2", startDate="2020-12-01")
    await refresh_person_statuses(conn, date(2021, 1, 1))
    await repick_persons(conn)
    back = await get_person(conn, olaf.id)
    assert (back.status, back.label, back.birth_date) == (ACTIVE, None, "1958-06-14")

    data = PersonWrite(facts=facts(name="Olaf Scholz"))
    named, _ = await write_person(conn, "wikidata", "Q10", data, op)
    assert named.label == "Olaf Scholz" and await indexed(conn, olaf)


@pytest.mark.asyncio
async def test_the_sweep_leaves_a_decided_person_alone(
    conn: AsyncConnection,
    olaf: Person,
    op: Operation,
) -> None:
    await restrict_person(conn, olaf.id, op)
    assert await refresh_person_statuses(conn, GRACE_ENDS) == (0, 0)
    kept = await get_person(conn, olaf.id)
    assert (kept.status, kept.label) == (RESTRICTED, "Olaf Scholz")

    released = await release_person(conn, olaf.id, GRACE_ENDS, op)
    assert released.status == LAPSED
    with pytest.raises(InvalidWrite):
        await release_person(conn, olaf.id, GRACE_ENDS, op)


@pytest.mark.asyncio
async def test_a_suppressed_person_is_slimmed_at_once_and_takes_no_person_writes(
    conn: AsyncConnection,
    olaf: Person,
    account: Account,
    op: Operation,
) -> None:
    suppressed = await suppress_person(conn, olaf.id, op)
    assert (suppressed.status, suppressed.label, suppressed.birth_date) == (
        SUPPRESSED,
        None,
        "1958-06-14",
    )
    assert await person_fact_rows(conn) == 0
    with pytest.raises(InvalidWrite) as exc:
        await write_person(conn, "wikidata", "Q10", PersonWrite(label="O"), op)
    assert exc.value.loc == ("path",)
    await hold(conn, op, "T2", "Q2", startDate="2020-12-01")
    assert len(await live_tenure_ids_of_person(conn, olaf.id)) == 2

    await write_person(conn, "zavod", "x", PersonWrite(label="Other"), op)
    with pytest.raises(Conflict):
        await merge_persons(conn, [ref("wikidata", "Q10"), ref("zavod", "x")], op)
    same_as = PersonWrite(same_as=[ref("wikidata", "Q10")])
    with pytest.raises(Conflict):
        await write_person(conn, "zavod", "x", same_as, op)

    released = await release_person(conn, olaf.id, date(2021, 1, 1), op)
    assert released.status == ACTIVE


@pytest.mark.parametrize("decide", [restrict_person, suppress_person])
@pytest.mark.asyncio
async def test_a_decided_person_is_not_deleted(
    conn: AsyncConnection,
    olaf: Person,
    decide: Callable[[AsyncConnection, int, Operation], Awaitable[Person]],
    op: Operation,
) -> None:
    await decide(conn, olaf.id, op)
    with pytest.raises(InvalidWrite):
        await delete_person(conn, olaf.id, op)


@pytest.mark.asyncio
async def test_a_restricted_person_keeps_their_facts(
    conn: AsyncConnection,
    olaf: Person,
    account: Account,
    op: Operation,
) -> None:
    name = (await read_person(conn, olaf)).facts["name"]
    await restrict_person(conn, olaf.id, op)
    with pytest.raises(InvalidWrite):
        await retire_facts(conn, op, [f.id for f in name])
    with pytest.raises(InvalidWrite):
        await retire_record_facts(conn, person_table, "wikidata", "Q10", op)
