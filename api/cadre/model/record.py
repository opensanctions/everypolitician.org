from datetime import datetime

from pydantic import BaseModel
from sqlalchemy import Column, DateTime, Index, Integer, Table, Text, func

from cadre.model.base import metadata

record_table = Table(
    "record",
    metadata,
    Column("resource", Text, primary_key=True),
    Column("namespace", Text, primary_key=True),
    Column("key", Text, primary_key=True),
    # No foreign key: the table it points into depends on `resource`.
    Column("resource_id", Integer, nullable=False),
    Column(
        "first_seen", DateTime(timezone=True), nullable=False, server_default=func.now()
    ),
    Column(
        "last_seen", DateTime(timezone=True), nullable=False, server_default=func.now()
    ),
    Index("ix_record_resource_id", "resource", "resource_id"),
)


class Record(BaseModel):
    """One external identifier of one resource, the handle that writes address."""

    resource: str
    namespace: str
    key: str
    resource_id: int
    first_seen: datetime
    last_seen: datetime
