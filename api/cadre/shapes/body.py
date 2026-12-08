"""Wire shapes of the body resource."""

from collections.abc import Sequence

from pydantic import Field

from cadre.model import Body, Record, Status
from cadre.shapes.common import RecordRead, RecordRef, ResourceWrite
from cadre.shapes.fact import FactsRead


class BodyWrite(ResourceWrite):
    """A body: an organisation positions sit in, state or not, with a jurisdiction."""

    REQUIRED = frozenset({"territory"})

    label: str | None = Field(
        default=None,
        examples=["Deutsche Bundesbank"],
        description=(
            "Picked from the name, then the alias facts when a write leaves it "
            "empty; a create with neither is refused."
        ),
    )
    body_type_code: str | None = Field(
        default=None,
        examples=["central_bank"],
        description="Null until the body is aligned to a type.",
    )
    territory: RecordRef | None = Field(
        default=None,
        description=(
            "The jurisdiction, for state and non-state bodies alike: a party's or a "
            "church's subnational organisation is a body of its own in its territory."
        ),
    )
    seat: RecordRef | None = Field(
        default=None, description="Where the body sits, when that differs."
    )
    parent: RecordRef | None = Field(
        default=None,
        description=(
            "The body this one is part of: a committee's legislature, a party's "
            "national organisation."
        ),
    )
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
