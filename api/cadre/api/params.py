"""Query parameters, route descriptions and the write dependency shared by routers."""

from datetime import date
from typing import Annotated, Any

from fastapi import Depends, Query, Request

from cadre.auth import AccountDep
from cadre.authz import AuthzDep
from cadre.logic.operation import Operation

LimitQuery = Annotated[int, Query(ge=1, le=1000)]
OffsetQuery = Annotated[int, Query(ge=0)]
AsOfQuery = Annotated[
    date | None, Query(description="The day the answer is for; today when absent.")
]
NoteQuery = Annotated[
    str | None,
    Query(
        description=(
            "Why the write was made, for its audit event: the `audit.note` of a call "
            "that has no body."
        )
    ),
]

MERGE_DESCRIPTION = (
    "Folds the resources holding the given records into the one with the lowest id "
    "and answers its detail read; records all on one resource are a no-op. Records, "
    "facts and the tenure ends that name them follow; the losers become tombstones "
    "that redirect a `GET` to the survivor. 409 when a rule keeps the resources "
    "distinct, 404 on a record nothing holds."
)


def note_param(note: NoteQuery = None) -> None:
    """Declare the `note` query parameter; `get_operation` reads it."""


# The note of a write without a body, for its `dependencies`.
NOTE = Depends(note_param)


async def get_operation(
    request: Request, account: AccountDep, authz: AuthzDep
) -> Operation:
    """Build the operation of a write call: its caller, its route, and what it sent.

    The note comes from the body's `audit` block or, for a call without a body, the
    `note` query parameter. The body is kept as sent; the route's shape has already
    validated it.
    """
    body: Any = await request.json() if await request.body() else None
    note = request.query_params.get("note") if body is None else None
    if isinstance(body, dict) and isinstance(body.get("audit"), dict):
        note = body["audit"].get("note")
    action = f"{request.method} {request.scope['route'].path}"
    return Operation(account, authz, action, body=body, note=note)


OperationDep = Annotated[Operation, Depends(get_operation)]
