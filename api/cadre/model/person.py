from datetime import datetime

from pydantic import BaseModel
from sqlalchemy import Column, Integer, Table, Text

from cadre.model.base import (
    changed_at_column,
    merged_into_column,
    metadata,
    timestamp_columns,
)

person_table = Table(
    "person",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("label", Text, nullable=False),
    # Partial ISO dates picked from the birthDate and deathDate facts: the earliest
    # of the most precise values, so of two death dates the one that ends a tenure
    # sooner wins.
    Column("birth_date", Text),
    Column("death_date", Text),
    merged_into_column("person"),
    *timestamp_columns(),
    changed_at_column(),
)


class Person(BaseModel):
    """One row of the person table."""

    id: int
    label: str
    birth_date: str | None
    death_date: str | None
    created_at: datetime
    updated_at: datetime
    changed_at: datetime
