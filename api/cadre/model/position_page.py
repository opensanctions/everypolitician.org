from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel
from sqlalchemy import (
    Column,
    DateTime,
    ForeignKey,
    Integer,
    Table,
    Text,
    UniqueConstraint,
)

from cadre.model.base import metadata, timestamp_columns


class PageStatus(StrEnum):
    candidate = "candidate"
    attached = "attached"
    rejected = "rejected"
    broken = "broken"


position_page_table = Table(
    "position_page",
    metadata,
    Column("id", Integer, primary_key=True),
    # Pages are an artefact of the position, so they go with it.
    Column(
        "position_id",
        Integer,
        ForeignKey("position.id", ondelete="CASCADE"),
        nullable=False,
    ),
    # The same URL can describe several positions.
    Column("url", Text, nullable=False),
    Column("status", Text, nullable=False),
    # How the URL was found: a Wikipedia reference, a search result.
    Column("method", Text),
    Column("read_at", DateTime(timezone=True)),
    # The bare name is a deliberate exception to the `_id` rule for foreign keys.
    Column("author", Integer, ForeignKey("account.id")),
    *timestamp_columns(),
    UniqueConstraint("position_id", "url"),
)


class PositionPage(BaseModel):
    """One row of the position_page table: a URL that may describe a position."""

    id: int
    position_id: int
    url: str
    status: PageStatus
    method: str | None
    read_at: datetime | None
    author: int | None
    created_at: datetime
    updated_at: datetime
