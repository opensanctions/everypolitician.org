"""Wire shapes of the position resource."""

from collections.abc import Sequence

from pydantic import Field

from cadre.model import Position, Record, Status
from cadre.shapes.common import RecordRead, RecordRef, WriteModel


class PositionWrite(WriteModel):
    REQUIRED = frozenset({"label", "territory"})

    label: str | None = Field(default=None, examples=["Minister of Finance"])
    position_type_code: str | None = Field(
        default=None, examples=["government.minister"]
    )
    # The territory that entrusts the function, independent of the body's.
    territory: RecordRef | None = None
    body: RecordRef | None = None
    status: Status | None = Status.active
    expected_size: int | None = Field(default=None, ge=0)
    # Further records to attach to the position this write addresses.
    same_as: list[RecordRef] = Field(default_factory=list)


class PositionRead(Position):
    records: list[RecordRead]

    @classmethod
    def of(cls, position: Position, records: Sequence[Record]) -> "PositionRead":
        """Build the read shape from a row and its records."""
        return cls(
            **position.model_dump(),
            records=[RecordRead.model_validate(r) for r in records],
        )


class SuccessorWrite(WriteModel):
    """A link from the position the write addresses to the one that replaced it."""

    APPLIED = frozenset({"successor"})

    # The pair addresses the link, so every write names the successor.
    successor: RecordRef
    source_url: str | None = None
    note: str | None = None
