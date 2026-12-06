"""Wire shapes of the regime and rule resources."""

from pydantic import BaseModel, Field

from cadre.model import Level, Rule, Scope
from cadre.shapes.common import RecordRef


class RegimeWrite(BaseModel):
    label: str = Field(examples=["EU Anti-Money Laundering Regulation"])
    summary: str | None = None
    description: str | None = None
    issuer: RecordRef
    source_url: str | None = None


class RuleLink(BaseModel):
    """A position type a rule covers, with a note on how the rule reads it."""

    type: str = Field(examples=["government.minister"])
    note: str | None = None


class RuleWrite(BaseModel):
    regime_code: str = Field(examples=["EU-AMLR"])
    label: str
    citation: str | None = None
    quote: str | None = None
    levels: list[Level]
    min_population: int | None = Field(default=None, ge=0)
    # Days; the regime requires at least this, null means it never lapses.
    after_office_minimum: int | None = Field(default=None, ge=0)
    # Days; the rule stops applying after this, null means no end.
    max_retention: int | None = Field(default=None, ge=0)
    scope: Scope
    # Replaces the rule's links as a whole.
    position_types: list[RuleLink] = []


class RuleRead(Rule):
    position_types: list[RuleLink]
