from datetime import datetime
from typing import Any

from pydantic import BaseModel
from sqlalchemy import (
    BigInteger,
    Column,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    Integer,
    Table,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB

from cadre.model.base import metadata

audit_event_table = Table(
    "audit_event",
    metadata,
    # 64-bit, as for facts: imports write one event per call, on every run.
    Column("id", BigInteger, Identity(), primary_key=True),
    Column("account_id", Integer, ForeignKey("account.id"), nullable=False),
    # The route: its method and its path template within the API version.
    Column("action", Text, nullable=False),
    Column("note", Text),
    # The request body as sent. Null for a call without one, and nullable so that a
    # person's removal can drop the personal data it carries.
    Column("body", JSONB(none_as_null=True)),
    # The records a merge moved, each with its namespace, key, from_id and to_id.
    Column("moved", JSONB(none_as_null=True)),
    # An event is never edited, so it has no `updated_at`.
    Column(
        "created_at", DateTime(timezone=True), nullable=False, server_default=func.now()
    ),
)

audit_resource_table = Table(
    "audit_resource",
    metadata,
    Column(
        "event_id",
        BigInteger,
        ForeignKey("audit_event.id", ondelete="CASCADE"),
        primary_key=True,
    ),
    Column("resource", Text, primary_key=True),
    # The resource's id as text, or the code of a resource addressed by code. No
    # foreign key, so a deleted resource keeps its history.
    Column("ref", Text, primary_key=True),
    Index("ix_audit_resource_ref", "resource", "ref", "event_id"),
)


class AuditEvent(BaseModel):
    """One row of the audit event table: one write call."""

    id: int
    account_id: int
    action: str
    note: str | None
    body: Any
    moved: list[dict[str, Any]] | None
    created_at: datetime
