"""Wire shapes of the territory resource."""

from collections.abc import Sequence

from pydantic import Field

from cadre.model import Level, Record, Status, Territory
from cadre.shapes.common import RecordRead, RecordRef, WriteModel


class TerritoryWrite(WriteModel):
    REQUIRED = frozenset({"label", "level"})

    code: str | None = Field(default=None, examples=["de-bw"])
    label: str | None = Field(default=None, examples=["Baden-Württemberg"])
    level: Level | None = None
    is_country: bool | None = False
    population: int | None = Field(default=None, ge=0)
    status: Status | None = Status.active
    parent: RecordRef | None = None
    # Further records to attach to the territory this write addresses.
    same_as: list[RecordRef] = Field(default_factory=list)


class TerritoryRead(Territory):
    records: list[RecordRead]

    @classmethod
    def of(cls, territory: Territory, records: Sequence[Record]) -> "TerritoryRead":
        """Build the read shape from a row and its records."""
        return cls(
            **territory.model_dump(),
            records=[RecordRead.model_validate(r) for r in records],
        )
