from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel
from sqlalchemy import Column, ForeignKey, Integer, Table, Text
from sqlalchemy.dialects.postgresql import ARRAY

from cadre.model.base import changed_at_column, metadata, timestamp_columns
from cadre.model.territory import Level


class Scope(StrEnum):
    """Whose officials a rule covers, relative to the regime's issuer."""

    # The issuer's own territory, or one within it at any depth.
    domestic = "domestic"
    # Any territory outside the issuer.
    foreign = "foreign"
    # A territory at the international or supranational level, such as un or eu.
    io = "io"
    # No territory constraint.
    any = "any"


regime_table = Table(
    "regime",
    metadata,
    Column("code", Text, primary_key=True),
    Column("label", Text, nullable=False),
    Column("summary", Text),
    Column("description", Text),
    Column("issuer_id", Integer, ForeignKey("territory.id"), nullable=False),
    Column("source_url", Text),
    *timestamp_columns(),
    changed_at_column(),
)

rule_table = Table(
    "rule",
    metadata,
    Column("code", Text, primary_key=True),
    Column("regime_code", Text, ForeignKey("regime.code"), nullable=False, index=True),
    Column("label", Text, nullable=False),
    Column("citation", Text),
    Column("quote", Text),
    Column("levels", ARRAY(Text), nullable=False),
    Column("min_population", Integer),
    # Days; the regime requires at least this, null means it never lapses.
    Column("after_office_minimum", Integer),
    # Days; the rule stops applying after this, null means no end.
    Column("max_retention", Integer),
    Column("scope", Text, nullable=False),
    *timestamp_columns(),
    changed_at_column(),
)

position_type_rule_table = Table(
    "position_type_rule",
    metadata,
    Column(
        "position_type_code",
        Text,
        ForeignKey("position_type.code"),
        primary_key=True,
    ),
    Column(
        "rule_code",
        Text,
        ForeignKey("rule.code", ondelete="CASCADE"),
        primary_key=True,
        index=True,
    ),
    Column("note", Text),
    *timestamp_columns(),
)


class Regime(BaseModel):
    """One row of the regime table."""

    code: str
    label: str
    summary: str | None
    description: str | None
    issuer_id: int
    source_url: str | None
    created_at: datetime
    updated_at: datetime
    changed_at: datetime


class Rule(BaseModel):
    """One row of the rule table."""

    code: str
    regime_code: str
    label: str
    citation: str | None
    quote: str | None
    levels: list[Level]
    min_population: int | None
    after_office_minimum: int | None
    max_retention: int | None
    scope: Scope
    created_at: datetime
    updated_at: datetime
    changed_at: datetime


class PositionTypeRule(BaseModel):
    """One row of the position_type_rule table: a position type a rule covers."""

    position_type_code: str
    rule_code: str
    note: str | None
    created_at: datetime
    updated_at: datetime
