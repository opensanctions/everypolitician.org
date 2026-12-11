"""The database model: tables on one metadata, and a typed row model per table."""

from cadre.model.account import Account, AccountKind, account_table
from cadre.model.audit import AuditEvent, audit_event_table, audit_resource_table
from cadre.model.base import metadata
from cadre.model.body import Body, body_table
from cadre.model.fact import Fact, Rank, fact_table
from cadre.model.person import DECIDED, REMOVED, Person, PersonStatus, person_table
from cadre.model.position import (
    Position,
    PositionSuccessor,
    position_successor_table,
    position_table,
)
from cadre.model.position_page import PageStatus, PositionPage, position_page_table
from cadre.model.reconcile import ReconcileRow, reconcile_table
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
from cadre.model.tenure import Tenure, TenureStatus, tenure_table
from cadre.model.territory import Level, Status, Territory, territory_table
from cadre.model.types import (
    BodyType,
    PositionType,
    Role,
    body_type_table,
    position_type_table,
)
from cadre.model.world import world_table

__all__ = [
    "DECIDED",
    "REMOVED",
    "Account",
    "AccountKind",
    "AuditEvent",
    "Body",
    "BodyType",
    "Fact",
    "Level",
    "PageStatus",
    "Person",
    "PersonStatus",
    "Position",
    "PositionPage",
    "PositionSuccessor",
    "PositionType",
    "PositionTypeRule",
    "Rank",
    "ReconcileRow",
    "Record",
    "Regime",
    "Role",
    "Rule",
    "Scope",
    "Status",
    "Tenure",
    "TenureStatus",
    "Territory",
    "account_table",
    "audit_event_table",
    "audit_resource_table",
    "body_table",
    "body_type_table",
    "fact_table",
    "metadata",
    "person_table",
    "position_page_table",
    "position_successor_table",
    "position_table",
    "position_type_rule_table",
    "position_type_table",
    "reconcile_table",
    "record_table",
    "regime_table",
    "rule_table",
    "tenure_table",
    "territory_table",
    "world_table",
]
