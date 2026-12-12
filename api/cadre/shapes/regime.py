"""Wire shapes of the regime and rule resources."""

from pydantic import BaseModel, Field

from cadre.model import Level, Rule, Scope
from cadre.shapes.common import RecordRef, WriteModel


class RegimeWrite(WriteModel):
    """A regulatory regime mandating the capture of PEP data on specific entities."""

    REQUIRED = frozenset({"label", "issuer"})

    label: str | None = Field(
        default=None, examples=["EU Anti-Money Laundering Regulation"]
    )
    summary: str | None = None
    description: str | None = None
    issuer: RecordRef | None = Field(
        default=None,
        description="The territory that issues the regime, hence a record.",
    )
    source_url: str | None = None


class RuleLink(BaseModel):
    """A position type a rule covers, with a note on how the rule reads it."""

    type: str = Field(examples=["government.minister"])
    note: str | None = None


class RuleWrite(WriteModel):
    """One clause of a regime: the position types, territories and period it covers."""

    REQUIRED = frozenset({"regime_code", "label", "levels", "scope"})
    APPLIED = frozenset({"position_types"})

    regime_code: str | None = Field(default=None, examples=["EU-AMLR"])
    label: str | None = None
    citation: str | None = None
    quote: str | None = None
    levels: list[Level] | None = Field(
        default=None, description="The territory levels the rule applies at."
    )
    min_population: int | None = Field(
        default=None,
        ge=0,
        description=(
            "Tested against the position's own territory; in practice it applies "
            "only to cities."
        ),
    )
    after_office_minimum: int | None = Field(
        default=None,
        ge=0,
        description="Days; the regime requires at least this, null means it never "
        "lapses.",
    )
    max_retention: int | None = Field(
        default=None,
        ge=0,
        description="Days; the rule stops applying after this, null means no end.",
    )
    scope: Scope | None = Field(
        default=None,
        description="Whose officials the rule covers, relative to the issuer.",
    )
    position_types: list[RuleLink] | None = Field(
        default_factory=list,
        description="Replaces the rule's links as a whole when given.",
    )


class RuleRead(Rule):
    position_types: list[RuleLink]
