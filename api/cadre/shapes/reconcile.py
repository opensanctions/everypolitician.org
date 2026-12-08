"""Wire shapes of a reconcile query: what a caller knows about the thing it seeks."""

import re
from enum import StrEnum
from typing import Annotated

from pydantic import AfterValidator, BaseModel, Field

from cadre.model import (
    body_table,
    body_type_table,
    person_table,
    position_table,
    position_type_table,
    territory_table,
)
from cadre.shapes.common import RecordRef

# The resources a row of the index can name as a neighbour.
ADJACENT_RESOURCES = frozenset(
    t.name
    for t in (
        person_table,
        position_table,
        body_table,
        territory_table,
        position_type_table,
        body_type_table,
    )
)
ADJACENT_RE = re.compile(r"^([a-z_]+):(\S+)$")


def check_adjacent(value: str) -> str:
    match = ADJACENT_RE.match(value)
    if match is None or match.group(1) not in ADJACENT_RESOURCES:
        raise ValueError(f"Not a resource:id reference: {value!r}")
    return value


Adjacent = Annotated[str, AfterValidator(check_adjacent)]


class Match(StrEnum):
    """How the query's terms combine: any of them, ranked, or all of them."""

    any = "any"
    all = "all"


class TerritoryScope(StrEnum):
    """How far a query territory reaches along the hierarchy."""

    # The territory and everything below it.
    below = "below"
    # Also everything above it: a regional query reaches national positions.
    chain = "chain"


class ReconcileTerms(BaseModel):
    """The part of a query every resource takes: terms, how they combine, the page."""

    names: list[str] = Field(
        default_factory=list,
        examples=[["Olaf Scholz"]],
        description="Free text, each folded into prefix terms.",
    )
    match: Match = Match.any
    limit: int = Field(default=100, ge=1, le=1000)
    offset: int = Field(default=0, ge=0)


class ReconcileQuery(ReconcileTerms):
    """A query for a record-addressed resource: persons, positions, bodies, territories.

    `like` builds the query from an existing resource's own names and neighbours and
    leaves that resource out of the answer, for finding its duplicates. `adjacent`
    names neighbours as `resource:id`, such as the position a person is known to hold.
    """

    territory: list[int] = Field(
        default_factory=list,
        description=(
            "A hard filter, expanded per `territory_scope`. A row without "
            "territories passes every filter, so a person without tenures stays "
            "findable instead of getting duplicated."
        ),
    )
    territory_scope: TerritoryScope = TerritoryScope.below
    adjacent: list[Adjacent] = Field(
        default_factory=list,
        examples=[["position:12", "body_type:legislature"]],
        description=(
            "Neighbours as `resource:id`; a row sharing one ranks twice as high. "
            "Resolve an external id through the record lookup first."
        ),
    )
    like: RecordRef | None = Field(
        default=None,
        description=(
            "An existing resource whose names and neighbours become the query and "
            "which is left out of the answer."
        ),
    )


class CodedReconcileQuery(ReconcileTerms):
    """A query for a reference resource, which has no territory and no neighbours."""

    like: str | None = Field(default=None, examples=["government.minister"])
