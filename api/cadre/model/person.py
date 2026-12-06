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
    merged_into_column("person"),
    *timestamp_columns(),
    changed_at_column(),
)


class Person(BaseModel):
    """One row of the person table."""

    id: int
    label: str
    created_at: datetime
    updated_at: datetime
    changed_at: datetime
