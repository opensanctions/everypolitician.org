"""Wire shapes of the audit log: the note a write carries, and the events it reads."""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class AuditWrite(BaseModel):
    """What a write tells the audit log about itself."""

    note: str | None = Field(
        default=None,
        description=(
            "Why the write was made, such as why two resources were merged or how its "
            "values were inferred. Stored on the write's audit event, not interpreted."
        ),
    )


class MovedRecord(BaseModel):
    """A record a merge moved from one resource to another."""

    namespace: str
    key: str
    from_id: int
    to_id: int


class TouchedResource(BaseModel):
    """A resource an event touched: its id as text, or its code."""

    resource: str
    ref: str


class EventRead(BaseModel):
    """One write call: who made it, on which route, with what, and what it touched."""

    id: int
    account_id: int
    action: str = Field(
        description="The route: its method and its path within the API version.",
        examples=["PATCH /persons/r/{namespace}/{key}"],
    )
    note: str | None
    body: Any = Field(description="The request body as sent; null when it had none.")
    moved: list[MovedRecord]
    resources: list[TouchedResource]
    created_at: datetime
