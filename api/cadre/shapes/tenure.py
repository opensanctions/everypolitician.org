"""Wire shapes of the tenure resource."""

from collections.abc import Sequence
from datetime import datetime

from followthemoney.types import registry
from pydantic import BaseModel, Field, field_validator

from cadre.model import Record, Tenure, TenureStatus
from cadre.shapes.common import RecordRead, RecordRef, ResourceWrite
from cadre.shapes.fact import FactsRead

DATE_FIELDS = ("start_date", "end_date", "term_start", "term_end", "declaration_date")


class TenureWrite(ResourceWrite):
    REQUIRED = frozenset({"person", "position"})

    person: RecordRef | None = None
    position: RecordRef | None = None
    start_date: str | None = Field(default=None, examples=["2021-12-08"])
    end_date: str | None = Field(default=None, examples=["2025-05-06"])
    term_start: str | None = None
    term_end: str | None = None
    declaration_date: str | None = None
    status: TenureStatus | None = TenureStatus.unknown

    @field_validator(*DATE_FIELDS)
    @classmethod
    def clean_date(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = registry.date.clean(value)
        if cleaned is None:
            raise ValueError(f"Not a partial ISO date: {value!r}")
        return cleaned


class TenureRead(BaseModel):
    id: int
    # The ends as stored, and the resources whose records they name now.
    person: RecordRef
    person_id: int | None
    position: RecordRef
    position_id: int | None
    start_date: str | None
    end_date: str | None
    term_start: str | None
    term_end: str | None
    declaration_date: str | None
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
