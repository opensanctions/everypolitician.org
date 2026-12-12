from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel
from sqlalchemy import Column, Integer, Table, Text

from cadre.model.base import (
    changed_at_column,
    merged_into_column,
    metadata,
    timestamp_columns,
)


class PersonStatus(StrEnum):
    """Whether cadre processes a person's data.

    Processing stops when the legal basis runs out (lapsed), is overridden by an
    objection or erasure (suppressed), or is in dispute (restricted).
    """

    active = "active"
    # Nothing retains the person any more; computed by the sweep.
    lapsed = "lapsed"
    # Kept but not used while a dispute is open; decided by a human.
    restricted = "restricted"
    # Not processed after a successful objection or erasure; decided by a human.
    suppressed = "suppressed"


# The states a human decides, which the sweep never overwrites.
DECIDED = frozenset({PersonStatus.restricted, PersonStatus.suppressed})
# The states whose picking keeps a slimmed person's life-date years.
REMOVED = frozenset({PersonStatus.lapsed, PersonStatus.suppressed})

person_table = Table(
    "person",
    metadata,
    Column("id", Integer, primary_key=True),
    # Null once a removed person is slimmed.
    Column("label", Text),
    # Partial ISO dates picked from the birthDate and deathDate facts: the earliest
    # of the most precise values, so of two death dates the one that ends a tenure
    # sooner wins.
    Column("birth_date", Text),
    Column("death_date", Text),
    Column("status", Text, nullable=False, server_default=PersonStatus.active.value),
    merged_into_column("person"),
    *timestamp_columns(),
    changed_at_column(),
)


class Person(BaseModel):
    """One row of the person table."""

    id: int
    label: str | None
    birth_date: str | None
    death_date: str | None
    status: PersonStatus
    created_at: datetime
    updated_at: datetime
    changed_at: datetime
