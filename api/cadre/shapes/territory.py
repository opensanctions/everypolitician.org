"""Wire shapes of the territory resource."""

from collections.abc import Sequence

from pydantic import Field

from cadre.model import Level, Record, Status, Territory
from cadre.shapes.common import RecordRead, RecordRef, ResourceWrite
from cadre.shapes.fact import FactsRead


class TerritoryWrite(ResourceWrite):
    REQUIRED = frozenset({"label", "level"})

    code: str | None = Field(default=None, examples=["de-bw"])
    label: str | None = Field(default=None, examples=["Baden-Württemberg"])
    level: Level | None = None
    is_country: bool | None = False
    population: int | None = Field(default=None, ge=0)
    status: Status | None = Status.active
    parent: RecordRef | None = None


class TerritoryRead(Territory):
    records: list[RecordRead]

    @classmethod
    def of(cls, territory: Territory, records: Sequence[Record]) -> "TerritoryRead":
        """Build the read shape from a row and its records."""
        return cls(
            **territory.model_dump(),
            records=[RecordRead.model_validate(r) for r in records],
        )


class TerritoryDetail(TerritoryRead):
    """A territory with its live facts, as single reads and writes answer."""

    facts: FactsRead


class TerritoryHit(TerritoryRead):
    """A territory as a reconcile query answers it, with its rank."""

    score: float
