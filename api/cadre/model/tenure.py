from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel
from sqlalchemy import Column, Index, Integer, Table, Text

from cadre.model.base import (
    changed_at_column,
    merged_into_column,
    metadata,
    timestamp_columns,
)


class TenureStatus(StrEnum):
    current = "current"
    ended = "ended"
    unknown = "unknown"


tenure_table = Table(
    "tenure",
    metadata,
    Column("id", Integer, primary_key=True),
    # The ends are records, not ids, so a merge that moves the records carries the
    # tenure along without touching it. No foreign key can see them; deletes of a
    # person or position check them in `delete_resource`.
    Column("person_namespace", Text, nullable=False),
    Column("person_key", Text, nullable=False),
    Column("position_namespace", Text, nullable=False),
    Column("position_key", Text, nullable=False),
    # Partial ISO dates: 2019, 2019-05, 2019-05-03.
    Column("start_date", Text),
    Column("end_date", Text),
    Column("term_start", Text),
    Column("term_end", Text),
    Column("declaration_date", Text),
    Column("status", Text, nullable=False),
    merged_into_column("tenure"),
    *timestamp_columns(),
    changed_at_column(),
    Index("ix_tenure_person", "person_namespace", "person_key"),
    Index("ix_tenure_position", "position_namespace", "position_key"),
)


class Tenure(BaseModel):
    """One row of the tenure table: a person holding a position for one term."""

    id: int
    person_namespace: str
    person_key: str
    position_namespace: str
    position_key: str
    start_date: str | None
    end_date: str | None
    term_start: str | None
    term_end: str | None
    declaration_date: str | None
    status: TenureStatus
    created_at: datetime
    updated_at: datetime
    changed_at: datetime


# The dates two tenures must agree on to describe one term.
DATED = ("start_date", "end_date", "term_start", "term_end")


def compatible_dates(a: Tenure, b: Tenure) -> bool:
    """Tell whether two tenures can describe the same term, by their dates.

    No date may contradict: each is missing on one side or agrees at the coarser
    precision given, so 2021 beside 2021-12-08 is compatible and 2018 beside 2021 is
    not. Partial ISO dates make that a prefix test.
    """
    for name in DATED:
        x, y = getattr(a, name), getattr(b, name)
        if x is None or y is None:
            continue
        if not (x.startswith(y) or y.startswith(x)):
            return False
    return True
