"""Wire shapes of exposure: what the regimes say about a position, a tenure or a person.

Each shape nests the one below it, so a person's answer carries the evidence: the
tenures, their windows under each rule, and the positions those rules came from.
"""

from datetime import date
from enum import StrEnum

from pydantic import BaseModel, Field

from cadre.model import Status, TenureStatus


class WindowState(StrEnum):
    """What one rule says about a tenure on a given day."""

    # The regime requires PEP treatment: in office, or within `after_office_minimum`.
    exposed = "exposed"
    # The regime only permits continued treatment, within `max_retention`.
    retained = "retained"
    lapsed = "lapsed"


class Discard(StrEnum):
    """The system rule that removes a person from exposure altogether."""

    dead = "dead"
    aged = "aged"
    minor = "minor"


class PositionExposure(BaseModel):
    """The rules, regimes and topics of a position: the policy side of exposure."""

    position: int
    status: Status = Field(
        description="A historical position has no rules and no regimes."
    )
    rules: list[str] = Field(description="Codes of the rules that cover the position.")
    regimes: list[str] = Field(description="Codes of the regimes of those rules.")
    topics: list[str] = Field(
        description=(
            "FollowTheMoney topics of the position type, the body type and the "
            "territory's level."
        )
    )


class RuleWindow(BaseModel):
    """What one rule says about a tenure on the day asked about."""

    rule: str
    regime: str
    state: WindowState
    exposed_until: date | None = Field(
        description="Last day the regime requires treatment; null means no end."
    )
    retained_until: date | None = Field(
        description="Last day the regime permits treatment; null means no end."
    )


class Retention(BaseModel):
    """How long the data on a tenure is kept, by the longest named period."""

    rule: str = Field(description="The rule naming the longest `max_retention`.")
    until: date | None = Field(
        description="Last retained day; null while the tenure may still be held."
    )


class TenureExposure(BaseModel):
    """A tenure's windows under every rule of its position, and its retention."""

    tenure: int
    as_of: date
    position: PositionExposure
    status: TenureStatus
    ended_on: str | None
    windows: list[RuleWindow] = Field(
        description=(
            "One per rule of the position; none when the position is historical or "
            "the tenure starts after `as_of`."
        )
    )
    retention: Retention | None = Field(
        description=(
            "Null when no rule of the position names a period: the tenure keeps "
            "nobody in the export."
        )
    )


class RegimeExposure(BaseModel):
    """What one regime says about a person, folded over their tenures."""

    regime: str
    state: WindowState = Field(description="Exposed or retained, never lapsed.")
    until: date | None = Field(
        description="Last day any window under the regime holds; null means no end."
    )


class PersonExposure(BaseModel):
    """The regimes that apply to a person and how long their data is kept."""

    person: int
    as_of: date
    discarded: Discard | None = Field(
        description="The system rule that discards the person, if one does."
    )
    regimes: list[RegimeExposure] = Field(
        description="Narrowed by the `regime` filter; empty when discarded."
    )
    retained: bool = Field(
        description="Whether the data is kept on `as_of`: the exporter's test."
    )
    retained_until: date | None = Field(
        description=(
            "Last retained day over every tenure, cut by the system rules; null "
            "while a tenure may still be held, or when nothing retains the person."
        )
    )
    tenures: list[TenureExposure]
