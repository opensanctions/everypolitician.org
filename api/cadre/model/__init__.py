"""The database model: tables on one metadata, and a typed row model per table."""

from cadre.model.base import metadata
from cadre.model.body import Body, body_table
from cadre.model.position import (
    Position,
    PositionSuccessor,
    position_successor_table,
    position_table,
)
from cadre.model.record import Record, record_table
from cadre.model.regime import (
    PositionTypeRule,
    Regime,
    Rule,
    Scope,
    position_type_rule_table,
    regime_table,
    rule_table,
)
from cadre.model.territory import Level, Status, Territory, territory_table
from cadre.model.types import (
    BodyType,
    PositionType,
    Role,
    body_type_table,
    position_type_table,
)

__all__ = [
    "Body",
    "BodyType",
    "Level",
    "Position",
    "PositionSuccessor",
    "PositionType",
    "PositionTypeRule",
    "Record",
    "Regime",
    "Role",
    "Rule",
    "Scope",
    "Status",
    "Territory",
    "body_table",
    "body_type_table",
    "metadata",
    "position_successor_table",
    "position_table",
    "position_type_rule_table",
    "position_type_table",
    "record_table",
    "regime_table",
    "rule_table",
    "territory_table",
]
