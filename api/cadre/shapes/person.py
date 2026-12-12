"""Wire shapes of the person resource."""

from collections.abc import Sequence

from pydantic import Field

from cadre.model import Person, Record
from cadre.shapes.common import RecordRead, ResourceWrite
from cadre.shapes.fact import FactsRead


class PersonWrite(ResourceWrite):
    """A person: a holder of positions; everything beyond the label is facts."""

    label: str | None = Field(
        default=None,
        examples=["Olaf Scholz"],
        description=(
            "Picked from the name, then the alias facts when a write leaves it "
            "empty; a create with neither is refused."
        ),
    )


class PersonRead(Person):
    records: list[RecordRead]

    @classmethod
    def of(cls, person: Person, records: Sequence[Record]) -> "PersonRead":
        """Build the read shape from a row and its records."""
        return cls(
            **person.model_dump(),
            records=[RecordRead.model_validate(r) for r in records],
        )


class PersonDetail(PersonRead):
    """A person with its live facts, as single reads and writes answer."""

    facts: FactsRead


class PersonHit(PersonRead):
    """A person as a reconcile query answers it, with its rank."""

    score: float
