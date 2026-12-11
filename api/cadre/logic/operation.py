"""Operations: one write call, its caller, and the audit event it leaves.

Every write route builds an `Operation` and hands it to logic, which reads the caller
from it and records on it what the call did: the resources it changed and the records
a merge moved. `commit` writes that down as one event in the call's transaction, then
commits, so a change never exists without its event and a failed call leaves neither.
A call that changed nothing touched nothing, and leaves no event. Reads take no
operation, and neither does reprocessing, which has no caller.
"""

from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import insert
from sqlalchemy.ext.asyncio import AsyncConnection

from cadre.authz import Authz
from cadre.model import Account, audit_event_table, audit_resource_table
from cadre.shapes.audit import MovedRecord


@dataclass
class Operation:
    """One write call: who makes it, what was sent, and what it did."""

    account: Account
    authz: Authz
    # The route: its method and its path template within the API version.
    action: str
    body: Any = None
    note: str | None = None
    touched: set[tuple[str, str]] = field(default_factory=set)
    moved: list[MovedRecord] = field(default_factory=list)

    def touch(self, resource: str, ref: int | str) -> None:
        """Note a resource the call changed, by id or, for coded resources, code.

        Only a change is noted: a write that leaves a resource as it was does not
        touch it, so that a call which changed nothing leaves no event.
        """
        self.touched.add((resource, str(ref)))

    def move(self, namespace: str, key: str, from_id: int, to_id: int) -> None:
        """Note a record a merge moved."""
        record = MovedRecord(namespace=namespace, key=key, from_id=from_id, to_id=to_id)
        self.moved.append(record)


async def commit(conn: AsyncConnection, op: Operation) -> None:
    """Write the operation's audit event, if it touched anything, and commit."""
    if not op.touched:
        await conn.commit()
        return
    moved = [m.model_dump() for m in op.moved] or None
    event = insert(audit_event_table).values(
        account_id=op.account.id,
        action=op.action,
        note=op.note,
        body=op.body,
        moved=moved,
    )
    event_id = (
        await conn.execute(event.returning(audit_event_table.c.id))
    ).scalar_one()
    if op.touched:
        rows = [
            {"event_id": event_id, "resource": resource, "ref": ref}
            for resource, ref in sorted(op.touched)
        ]
        await conn.execute(insert(audit_resource_table), rows)
    await conn.commit()
