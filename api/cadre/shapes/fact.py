"""Wire shapes of facts: the inline write block, the read shape and batch retirement."""

from datetime import datetime

from pydantic import BaseModel, Field

from cadre.model import Rank
from cadre.shapes.audit import AuditWrite


class FactWrite(BaseModel):
    """One value of a property, sent inline with a resource write.

    The property, value and lang are the claim, which identifies the fact within a
    record and author; the rest is its support. Sending a live claim again refreshes
    its support in place, and a different value or lang is a new fact.
    """

    value: str = Field(examples=["Baden-Württemberg"])
    original_value: str | None = Field(
        default=None,
        description=(
            "The value before cleaning; the value as sent when left out, and null "
            "when cleaning changed nothing."
        ),
    )
    lang: str | None = Field(default=None, examples=["deu"])
    source_url: str | None = None
    origin: str | None = Field(
        default=None, description="The mechanism that produced the value."
    )
    rank: Rank = Field(
        default=Rank.unsourced,
        description=(
            "The kind of source behind the value, or `deprecated` for a value known "
            "to be false and kept so that no import reinstates it. `derived` marks "
            "the facts cadre produces from data it already holds; a write may not "
            "send it."
        ),
    )


class FactRead(BaseModel):
    id: int
    namespace: str = Field(description="The record the fact is attached to.")
    key: str
    value: str
    original_value: str | None
    lang: str | None
    source_url: str | None
    origin: str | None
    rank: Rank
    author: int = Field(description="The account that wrote the fact.")
    created_at: datetime
    updated_at: datetime


class RecordFactRead(FactRead):
    """A fact in the listing of one record's facts, which can include retired ones."""

    deleted_at: datetime | None


# Facts by property name.
FactsWrite = dict[str, list[FactWrite]]
FactsRead = dict[str, list[FactRead]]


class FactIds(BaseModel):
    """The facts to retire together; one unknown id retires none of them."""

    ids: list[int] = Field(examples=[[1, 2]])
    audit: AuditWrite | None = None
