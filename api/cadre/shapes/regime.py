"""Wire shapes of the regime and rule resources."""

from pydantic import BaseModel, Field

from cadre.model import Level, Rule, Scope
from cadre.shapes.common import RecordRef, WriteModel


class RegimeWrite(WriteModel):
    REQUIRED = frozenset({"label", "issuer"})

    label: str | None = Field(
        default=None, examples=["EU Anti-Money Laundering Regulation"]
    )
    summary: str | None = None
    description: str | None = None
    issuer: RecordRef | None = None
    source_url: str | None = None


class RuleLink(BaseModel):
    """A position type a rule covers, with a note on how the rule reads it."""

    type: str = Field(examples=["government.minister"])
    note: str | None = None


class RuleWrite(WriteModel):
    REQUIRED = frozenset({"regime_code", "label", "levels", "scope"})
    APPLIED = frozenset({"position_types"})

    regime_code: str | None = Field(default=None, examples=["EU-AMLR"])
    label: str | None = None
    citation: str | None = None
    quote: str | None = None
    levels: list[Level] | None = None
    min_population: int | None = Field(default=None, ge=0)
    # Days; the regime requires at least this, null means it never lapses.
    after_office_minimum: int | None = Field(default=None, ge=0)
    # Days; the rule stops applying after this, null means no end.
    max_retention: int | None = Field(default=None, ge=0)
    scope: Scope | None = None
    # Replaces the rule's links as a whole when given.
    position_types: list[RuleLink] | None = Field(default_factory=list)


class RuleRead(Rule):
    position_types: list[RuleLink]
