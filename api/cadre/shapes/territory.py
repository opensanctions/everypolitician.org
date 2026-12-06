"""Wire shapes of the territory resource."""

from collections.abc import Sequence
from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field

from cadre.model import Record, Territory
from cadre.shapes.common import RecordRead, RecordRef


class Level(StrEnum):
    """Level of government, rigour's levels plus one below the municipality."""

    international = "international"
    supranational = "supranational"
    national = "national"
    regional = "regional"
    subregional = "subregional"
    municipal = "municipal"
    submunicipal = "submunicipal"


class Status(StrEnum):
    active = "active"
    # No longer exists, but its holders can still matter.
    dissolved = "dissolved"
    # Ceased before the temporal scope of the data; set by hand, not from dates.
    historical = "historical"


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


class TerritoryRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str | None
    label: str
    level: Level
    is_country: bool
    is_fixed: bool
    status: Status
    parent_id: int | None
    records: list[RecordRead]
    created_at: datetime
    updated_at: datetime

    @classmethod
    def of(cls, territory: Territory, records: Sequence[Record]) -> "TerritoryRead":
        """Build the read shape from a row and its records."""
        return cls(
            id=territory.id,
            code=territory.code,
            label=territory.label,
            level=Level(territory.level),
            is_country=territory.is_country,
            is_fixed=territory.is_fixed,
            status=Status(territory.status),
            parent_id=territory.parent_id,
            records=[RecordRead.model_validate(r) for r in records],
            created_at=territory.created_at,
            updated_at=territory.updated_at,
        )
