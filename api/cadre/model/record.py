from datetime import datetime

from pydantic import BaseModel
from sqlalchemy import Column, Index, Integer, Table, Text

from cadre.model.base import metadata, timestamp_columns

record_table = Table(
    "record",
    metadata,
    Column("resource", Text, primary_key=True),
    Column("namespace", Text, primary_key=True),
    Column("key", Text, primary_key=True),
    # No foreign key: the table it points into depends on `resource`.
    Column("resource_id", Integer, nullable=False),
    # `updated_at` moves whenever a write names the record, so an old one marks a
    # stale external ID.
    *timestamp_columns(),
    Index("ix_record_resource_id", "resource", "resource_id"),
)


class Record(BaseModel):
    """One external identifier of one resource, the handle that writes address."""

    resource: str
    namespace: str
    key: str
    resource_id: int
    created_at: datetime
    updated_at: datetime
