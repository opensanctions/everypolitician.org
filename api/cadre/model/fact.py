from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel
from sqlalchemy import (
    BigInteger,
    Column,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Identity,
    Index,
    Integer,
    Table,
    Text,
)

from cadre.model.base import metadata, timestamp_columns


class Rank(StrEnum):
    """The kind of source behind a fact, or the verdict that it is false.

    Rank is not an order of trust between sources: picking only excludes `deprecated`
    values, and export and derivation sort the rest out.
    """

    # Published by the body responsible for the fact: a government or parliament page,
    # an official gazette, a register, a court record.
    authority = "authority"
    # Journalism: newspapers, broadcasters, news agencies.
    media = "media"
    # Other websites, Wikipedia and Wikidata included.
    web = "web"
    # Compiled datasets and studies, curated reference data such as rigour included.
    research = "research"
    # No source vouches for the value; the default when a write gives none.
    unsourced = "unsourced"
    # Known to be false, kept so that no import reinstates it.
    deprecated = "deprecated"
    # Produced by cadre from data it already holds, never sent by a write; a job's
    # diff leaves it alone.
    derived = "derived"


fact_table = Table(
    "fact",
    metadata,
    # 64-bit: retired facts keep their ids, and jobs that retire and re-add facts on
    # every run use new ones.
    Column("id", BigInteger, Identity(), primary_key=True),
    Column("resource", Text, nullable=False),
    Column("namespace", Text, nullable=False),
    Column("key", Text, nullable=False),
    Column("property", Text, nullable=False),
    Column("value", Text, nullable=False),
    Column("original_value", Text),
    Column("lang", Text),
    Column("source_url", Text),
    Column("origin", Text),
    Column("rank", Text, nullable=False),
    # The bare names are a deliberate exception to the `_id` rule for foreign keys.
    Column("author", Integer, ForeignKey("account.id"), nullable=False),
    Column("checked_at", DateTime(timezone=True)),
    Column("checked_by", Integer, ForeignKey("account.id")),
    *timestamp_columns(),
    # A fact's claim never changes: a replacement retires the row and inserts a new
    # one. Only its support (original value, source URL, origin, rank) is updated.
    Column("deleted_at", DateTime(timezone=True)),
    # A hard-deleted resource takes its records, and the records take their facts.
    ForeignKeyConstraint(
        ["resource", "namespace", "key"],
        ["record.resource", "record.namespace", "record.key"],
        ondelete="CASCADE",
    ),
    Index("ix_fact_record", "resource", "namespace", "key"),
)


class Fact(BaseModel):
    """One row of the fact table: one value of one property, on one record."""

    id: int
    resource: str
    namespace: str
    key: str
    property: str
    value: str
    original_value: str | None
    lang: str | None
    source_url: str | None
    origin: str | None
    rank: Rank
    author: int
    checked_at: datetime | None
    checked_by: int | None
    created_at: datetime
    updated_at: datetime
    deleted_at: datetime | None
