import pytest
from sqlalchemy.ext.asyncio import AsyncConnection

from cadre.logic.audit import read_history
from cadre.logic.operation import Operation, commit
from cadre.shapes.audit import MovedRecord, TouchedResource


@pytest.mark.asyncio
async def test_commit_writes_one_event_of_what_the_operation_did(
    conn: AsyncConnection, op: Operation
) -> None:
    op.body = {"label": "Scholz", "audit": {"note": "Seen on the Bundestag page"}}
    op.note = "Seen on the Bundestag page"
    op.touch("person", 1)
    op.touch("person", 2)
    op.touch("regime", "eu")
    op.move("wikidata", "Q61053", 2, 1)
    await commit(conn, op)

    for resource, ref in [("person", "1"), ("person", "2"), ("regime", "eu")]:
        events, total = await read_history(conn, resource, ref, 10, 0)
        assert total == 1
        event = events[0]
        assert event.account_id == op.account.id
        assert event.action == "test"
        assert event.note == "Seen on the Bundestag page"
        assert event.body == op.body
        assert event.moved == [
            MovedRecord(namespace="wikidata", key="Q61053", from_id=2, to_id=1)
        ]
        assert event.resources == [
            TouchedResource(resource="person", ref="1"),
            TouchedResource(resource="person", ref="2"),
            TouchedResource(resource="regime", ref="eu"),
        ]
    assert await read_history(conn, "person", "3", 10, 0) == ([], 0)


@pytest.mark.asyncio
async def test_history_lists_a_resources_events_newest_first(
    conn: AsyncConnection, op: Operation
) -> None:
    for note in ["first", "second", "third"]:
        call = Operation(op.account, op.authz, "test", note=note)
        call.touch("person", 1)
        await commit(conn, call)

    events, total = await read_history(conn, "person", "1", 2, 0)
    assert total == 3
    assert [e.note for e in events] == ["third", "second"]
    assert events[0].body is None and events[0].moved == []
    events, _ = await read_history(conn, "person", "1", 2, 2)
    assert [e.note for e in events] == ["first"]
