"""Wire shapes of the person resource."""

from collections.abc import Sequence

from pydantic import Field

from cadre.model import Person, Record
from cadre.shapes.common import RecordRead, RecordRef, WriteModel


class PersonWrite(WriteModel):
    REQUIRED = frozenset({"label"})

    label: str | None = Field(default=None, examples=["Olaf Scholz"])
    # Further records to attach to the person this write addresses.
    same_as: list[RecordRef] = Field(default_factory=list)


class PersonRead(Person):
    records: list[RecordRead]

    @classmethod
    def of(cls, person: Person, records: Sequence[Record]) -> "PersonRead":
        """Build the read shape from a row and its records."""
        return cls(
            **person.model_dump(),
            records=[RecordRead.model_validate(r) for r in records],
        )
