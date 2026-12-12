from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel
from sqlalchemy import Column, ForeignKey, Table, Text
from sqlalchemy.dialects.postgresql import ARRAY

from cadre.model.base import changed_at_column, metadata, timestamp_columns


class Role(StrEnum):
    """The function a position type has within its body."""

    head = "head"
    chair = "chair"
    deputy = "deputy"
    member = "member"
    board_member = "board_member"
    senior = "senior"
    middle = "middle"
    junior = "junior"


body_type_table = Table(
    "body_type",
    metadata,
    Column("code", Text, primary_key=True),
    Column("label", Text, nullable=False),
    Column("description", Text),
    Column("topics", ARRAY(Text), nullable=False),
    Column("examples", ARRAY(Text), nullable=False),
    *timestamp_columns(),
    changed_at_column(),
)

position_type_table = Table(
    "position_type",
    metadata,
    Column("code", Text, primary_key=True),
    Column("body_type_code", Text, ForeignKey("body_type.code"), index=True),
    Column("role", Text, nullable=False),
    Column("label", Text, nullable=False),
    Column("description", Text),
    Column("topics", ARRAY(Text), nullable=False),
    Column("examples", ARRAY(Text), nullable=False),
    *timestamp_columns(),
    changed_at_column(),
)


class BodyType(BaseModel):
    """One row of the body_type table."""

    code: str
    label: str
    description: str | None
    topics: list[str]
    examples: list[str]
    created_at: datetime
    updated_at: datetime
    changed_at: datetime


class PositionType(BaseModel):
    """One row of the position_type table."""

    code: str
    body_type_code: str | None
    role: Role
    label: str
    description: str | None
    topics: list[str]
    examples: list[str]
    created_at: datetime
    updated_at: datetime
    changed_at: datetime
