"""Wire shapes of the tenure resource."""

from collections.abc import Sequence
from datetime import datetime

from pydantic import BaseModel, Field

from cadre.model import Record, Tenure, TenureStatus
from cadre.shapes.common import RecordRead, RecordRef, ResourceWrite
from cadre.shapes.fact import FactsRead

ENDS_DESCRIPTION = (
    "Stored as written and resolved to a resource on every read, so a merge that "
    "moves the record carries the tenure along."
)


class TenureWrite(ResourceWrite):
    """A tenure's ends and status; its dates are written as Occupancy facts.

    A write with a key no tenure holds creates one and folds it into the one live
    tenure of the same person and position whose dates agree at month precision:
    nobody starts or leaves one job twice in a month. A write to a known key never
    folds.
    """

    REQUIRED = frozenset({"person", "position"})

    person: RecordRef | None = Field(default=None, description=ENDS_DESCRIPTION)
    position: RecordRef | None = Field(default=None, description=ENDS_DESCRIPTION)
    status: TenureStatus | None = Field(
        default=TenureStatus.unknown,
        description=(
            "Derived from the dates where they tell; a status they don't contradict "
            "stays."
        ),
    )


class TenureRead(BaseModel):
    """A tenure as read, with its ends resolved and its dates picked.

    The ends come back as written beside the resources holding them now; the date
    columns are picked from the tenure's Occupancy facts and no write can set them.
    `ended_on` is the date the tenure counts as over from, for retention: the end
    date, else the term end, else the declaration date, a death of the holder
    replacing any of them when earlier; null while nothing says it is over, or the
    date is still to come.
    """

    id: int
    person: RecordRef
    person_id: int | None
    position: RecordRef
    position_id: int | None
    start_date: str | None
    end_date: str | None
    term_start: str | None
    term_end: str | None
    declaration_date: str | None
    ended_on: str | None
    status: TenureStatus
    created_at: datetime
    updated_at: datetime
    changed_at: datetime
    records: list[RecordRead]

    @classmethod
    def of(
        cls,
        tenure: Tenure,
        records: Sequence[Record],
        person_id: int | None,
        position_id: int | None,
    ) -> "TenureRead":
        """Build the read shape from a row, its records and its resolved ends."""
        row = tenure.model_dump()
        person = RecordRef(
            namespace=row.pop("person_namespace"), key=row.pop("person_key")
        )
        position = RecordRef(
            namespace=row.pop("position_namespace"), key=row.pop("position_key")
        )
        return cls(
            **row,
            person=person,
            person_id=person_id,
            position=position,
            position_id=position_id,
            records=[RecordRead.model_validate(r) for r in records],
        )


class TenureDetail(TenureRead):
    """A tenure with its live facts, as single reads and writes answer."""

    facts: FactsRead
