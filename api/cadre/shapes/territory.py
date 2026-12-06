"""Wire shapes of the territory resource."""

from collections.abc import Sequence

from pydantic import BaseModel, Field

from cadre.model import Level, Record, Status, Territory
from cadre.shapes.common import RecordRead, RecordRef


class TerritoryWrite(BaseModel):
    code: str | None = Field(default=None, examples=["de-bw"])
    label: str = Field(examples=["Baden-Württemberg"])
    level: Level
    is_country: bool = False
    # Controlled by rigour: never merged away, its code is rigour's.
    is_fixed: bool = False
    status: Status = Status.active
    parent: RecordRef | None = None
    # Further records to attach to the territory this write addresses.
    same_as: list[RecordRef] = []


class TerritoryRead(Territory):
    records: list[RecordRead]

    @classmethod
    def of(cls, territory: Territory, records: Sequence[Record]) -> "TerritoryRead":
        """Build the read shape from a row and its records."""
        return cls(
            **territory.model_dump(),
            records=[RecordRead.model_validate(r) for r in records],
        )
