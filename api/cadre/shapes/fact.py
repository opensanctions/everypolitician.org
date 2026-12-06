"""Wire shapes of facts: the inline write block, the read shape and batch retirement."""

from datetime import datetime

from pydantic import BaseModel, Field

from cadre.model import Rank


class FactWrite(BaseModel):
    """One value of a property, sent inline with a resource write."""

    value: str = Field(examples=["Baden-Württemberg"])
    # The value before cleaning; the value as sent when left out.
    original_value: str | None = None
    lang: str | None = Field(default=None, examples=["deu"])
    source_url: str | None = None
    # The mechanism that produced the value.
    origin: str | None = None
    rank: Rank = Rank.unsourced


class FactRead(BaseModel):
    id: int
    # The record the fact is attached to.
    namespace: str
    key: str
    value: str
    original_value: str | None
    lang: str | None
    source_url: str | None
    origin: str | None
    rank: Rank
    author: int
    created_at: datetime
    updated_at: datetime


class RecordFactRead(FactRead):
    """A fact in the listing of one record's facts, which can include retired ones."""

    deleted_at: datetime | None


# Facts by property name.
FactsWrite = dict[str, list[FactWrite]]
FactsRead = dict[str, list[FactRead]]


class FactIds(BaseModel):
    ids: list[int] = Field(examples=[[1, 2]])
