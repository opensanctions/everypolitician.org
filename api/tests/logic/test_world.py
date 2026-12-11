import asyncio
from datetime import UTC, datetime

import pytest
from sqlalchemy.ext.asyncio import AsyncConnection

from cadre.logic.operation import Operation
from cadre.logic.person import write_person
from cadre.logic.regime import write_rule
from cadre.logic.territory import write_territory
from cadre.logic.world import bump_world, cached_by_world, forget_world, read_version
from cadre.model import Level, Scope
from cadre.shapes.person import PersonWrite
from cadre.shapes.regime import RuleWrite
from cadre.shapes.territory import TerritoryWrite


@pytest.mark.asyncio
async def test_answers_are_kept_until_a_policy_write(
    conn: AsyncConnection,
    seeded: None,
    op: Operation,
) -> None:
    computed: list[tuple[str, int]] = []

    @cached_by_world
    async def predicate(conn: AsyncConnection, name: str, size: int) -> str:
        computed.append((name, size))
        return f"{name}:{size}:{datetime.now(UTC).isoformat()}"

    first = await predicate(conn, "a", 1)
    assert await predicate(conn, "a", 1) == first
    assert await predicate(conn, "a", 2) != first
    assert computed == [("a", 1), ("a", 2)]

    await write_person(conn, "wikidata", "Q1", PersonWrite(label="A"), op)
    assert await predicate(conn, "a", 1) == first
    assert len(computed) == 2

    version = await read_version(conn)
    data = TerritoryWrite(code="de", label="Germany", level=Level.national)
    await write_territory(conn, "rigour", "de", data, op)
    assert await read_version(conn) == version + 1
    assert await predicate(conn, "a", 1) != first
    assert len(computed) == 3

    rule = RuleWrite(regime_code="A", label="A-3", levels=[], scope=Scope.any)
    await write_rule(conn, "A-3", rule, op)
    await predicate(conn, "a", 1)
    assert len(computed) == 4

    forget_world()
    await predicate(conn, "a", 1)
    assert len(computed) == 5

    with pytest.raises(TypeError):
        await predicate(conn, "a", size=1)

    arrived, released = asyncio.Event(), asyncio.Event()

    @cached_by_world
    async def parked(conn: AsyncConnection, name: str) -> str:
        computed.append((name, 0))
        if name == "p":
            arrived.set()
            await released.wait()
        return name

    async def ask_p() -> str:
        return await parked(conn, "p")

    task = asyncio.create_task(ask_p())
    await arrived.wait()
    data = TerritoryWrite(code="fr", label="France", level=Level.national)
    await write_territory(conn, "rigour", "fr", data, op)
    await parked(conn, "q")
    released.set()
    assert await task == "p"
    await parked(conn, "p")
    assert computed[5:] == [("p", 0), ("q", 0), ("p", 0)]


@pytest.mark.asyncio
async def test_bump_counts_up_from_a_missing_row(conn: AsyncConnection) -> None:
    before = await read_version(conn)
    await bump_world(conn)
    await bump_world(conn)
    assert await read_version(conn) == before + 2
