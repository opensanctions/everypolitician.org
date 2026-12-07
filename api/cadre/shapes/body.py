"""Wire shapes of the body resource."""

from collections.abc import Sequence

from pydantic import Field

from cadre.model import Body, Record, Status
from cadre.shapes.common import RecordRead, RecordRef, ResourceWrite
from cadre.shapes.fact import FactsRead


class BodyWrite(ResourceWrite):
    REQUIRED = frozenset({"territory"})

    # Picked from the name and alias facts when a write leaves it empty.
    label: str | None = Field(default=None, examples=["Deutsche Bundesbank"])
    body_type_code: str | None = Field(default=None, examples=["central_bank"])
    # The jurisdiction; `seat` is where the body sits, when that differs.
    territory: RecordRef | None = None
    seat: RecordRef | None = None
    # The body this one is part of: a committee's legislature, a party's national
    # organisation.
    parent: RecordRef | None = None
    status: Status | None = Status.active
    expected_size: int | None = Field(default=None, ge=0)


class BodyRead(Body):
    records: list[RecordRead]

    @classmethod
    def of(cls, body: Body, records: Sequence[Record]) -> "BodyRead":
        """Build the read shape from a row and its records."""
        return cls(
            **body.model_dump(),
            records=[RecordRead.model_validate(r) for r in records],
        )


class BodyDetail(BodyRead):
    """A body with its live facts, as single reads and writes answer."""

    facts: FactsRead


class BodyHit(BodyRead):
    """A body as a reconcile query answers it, with its rank."""

    score: float
