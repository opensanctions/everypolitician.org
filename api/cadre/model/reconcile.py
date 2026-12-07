from datetime import datetime

from pydantic import BaseModel
from sqlalchemy import Column, DateTime, Index, Integer, Table, Text, func
from sqlalchemy.dialects.postgresql import ARRAY, TSVECTOR

from cadre.model.base import metadata

# One row per live resource of every reconcilable type, holding what a candidate
# lookup searches, filters and boosts on. Derived from the resource, its facts, its
# records and its neighbours; never written by a job.
reconcile_table = Table(
    "reconcile",
    metadata,
    Column("resource", Text, primary_key=True),
    # The resource's own address: its id, or its code for the reference resources,
    # which have no integer id.
    Column("key", Text, primary_key=True),
    Column("text", TSVECTOR, nullable=False),
    # The resource's own territories only; the hierarchy is expanded at query time.
    Column("territory_ids", ARRAY(Integer), nullable=False),
    # Neighbours as `resource:id` strings, so one row can point at several types.
    Column("adjacent", ARRAY(Text), nullable=False),
    Column(
        "indexed_at", DateTime(timezone=True), nullable=False, server_default=func.now()
    ),
    Index("ix_reconcile_text", "text", postgresql_using="gin"),
    Index("ix_reconcile_territory_ids", "territory_ids", postgresql_using="gin"),
    Index("ix_reconcile_adjacent", "adjacent", postgresql_using="gin"),
)


class ReconcileRow(BaseModel):
    """One row of the reconcile table."""

    resource: str
    key: str
    text: str
    territory_ids: list[int]
    adjacent: list[str]
    indexed_at: datetime
