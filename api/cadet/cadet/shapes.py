"""The API's read shapes, field for field as the server answers them.

Every shape refuses fields it does not know, so a change on the server side surfaces
as a validation error here rather than as data silently dropped.
"""

from datetime import date, datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict


class Shape(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Level(StrEnum):
    """Level of government, rigour's levels plus one below the municipality."""

    international = "international"
    supranational = "supranational"
    national = "national"
    regional = "regional"
    subregional = "subregional"
    municipal = "municipal"
    submunicipal = "submunicipal"


class Status(StrEnum):
    """Whether a territory exists today, or when it ceased to."""

    active = "active"
    # No longer exists, but its holders can still matter.
    dissolved = "dissolved"
    # Ceased before the temporal scope of the data; set by hand, not from dates.
    historical = "historical"


class Scope(StrEnum):
    """Whose officials a rule covers, relative to the regime's issuer."""

    domestic = "domestic"
    foreign = "foreign"
    io = "io"
    any = "any"


class Role(StrEnum):
    """The function a position type has within its body."""

    head = "head"
    chair = "chair"
    deputy = "deputy"
    member = "member"
    board_member = "board_member"
    senior = "senior"
    middle = "middle"
    junior = "junior"


class Rank(StrEnum):
    """The kind of source behind a fact, or the verdict that it is false."""

    authority = "authority"
    media = "media"
    web = "web"
    research = "research"
    unsourced = "unsourced"
    deprecated = "deprecated"
    # Produced by cadre from a resource's relations; a write may not send it, and a
    # job's diff leaves it alone.
    derived = "derived"


class Match(StrEnum):
    """How a reconcile query's terms combine: any of them, ranked, or all of them."""

    any = "any"
    all = "all"


class TerritoryScope(StrEnum):
    """How far a query territory reaches along the hierarchy."""

    # The territory and everything below it.
    below = "below"
    # Also everything above it: a regional query reaches national positions.
    chain = "chain"


class RecordRef(Shape):
    """A reference to a resource by one of its records: a namespace and a key.

    Namespaces are many and ad hoc (`wikidata`, `rigour`, a crawler's dataset); the
    API checks their format only. `ep` holds the API's own ids, so `ep`/`12` and the
    id 12 are the same resource. One external id sits on at most one live resource.
    """

    namespace: str
    key: str


class RecordRead(RecordRef):
    """A record as a read shows it; `updated_at` moves whenever a write names it."""

    created_at: datetime
    updated_at: datetime


class FactRead(Shape):
    """One value of a property, with its lineage: who said it, where from, how well.

    `namespace` and `key` are the record the fact is attached to, `author` the
    account that wrote it. `value` is cleaned by the property's FollowTheMoney type;
    `original_value` is what was sent when the two differ.
    """

    id: int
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


# Facts by FollowTheMoney property name.
FactsRead = dict[str, list[FactRead]]


class Page[T](Shape):
    """One page of a listing, in id order (code order for reference resources)."""

    results: list[T]
    total: int
    limit: int
    offset: int


class Territory(Shape):
    """A territory as lists show it: its columns and records, no facts.

    `code` is rigour's code and is null below rigour's territories. `parent_id` is
    the enclosing territory. `changed_at` moves only when a value, record or fact
    changed; `updated_at` on every write.
    """

    id: int
    code: str | None
    label: str
    level: Level
    is_country: bool
    parent_id: int | None
    status: Status
    population: int | None
    created_at: datetime
    updated_at: datetime
    changed_at: datetime
    records: list[RecordRead]


class TerritoryDetail(Territory):
    """A territory with its live facts across all its records, by property."""

    facts: FactsRead


class Regime(Shape):
    """A rulebook that says which positions count as exposed: the EU AMLR, FATF.

    `issuer_id` is the territory that issued it.
    """

    code: str
    label: str
    summary: str | None
    description: str | None
    issuer_id: int
    source_url: str | None
    created_at: datetime
    updated_at: datetime
    changed_at: datetime


class RuleLink(Shape):
    """A position type a rule covers, with a note on how the rule reads it."""

    type: str
    note: str | None


class Rule(Shape):
    """One clause of a regime, mapped onto levels of government and position types.

    `after_office_minimum` and `max_retention` are days; null means the exposure
    never lapses, or the rule has no end.
    """

    code: str
    regime_code: str
    label: str
    citation: str | None
    quote: str | None
    levels: list[Level]
    min_population: int | None
    after_office_minimum: int | None
    max_retention: int | None
    scope: Scope
    created_at: datetime
    updated_at: datetime
    changed_at: datetime
    position_types: list[RuleLink]


class BodyType(Shape):
    """A kind of body, such as a central bank; `topics` are FollowTheMoney topics."""

    code: str
    label: str
    description: str | None
    topics: list[str]
    examples: list[str]
    created_at: datetime
    updated_at: datetime
    changed_at: datetime


class PositionType(Shape):
    """A kind of position within a kind of body, such as a central bank board member.

    Positions are aligned to a type; exposure and topics derive from the alignment.
    """

    code: str
    body_type_code: str | None
    role: Role
    label: str
    description: str | None
    topics: list[str]
    examples: list[str]
    created_at: datetime
    updated_at: datetime
    changed_at: datetime


class TenureStatus(StrEnum):
    """Whether the person holds the position today, as far as the dates tell."""

    current = "current"
    ended = "ended"
    unknown = "unknown"


class PersonStatus(StrEnum):
    """Whether cadre processes a person's data."""

    active = "active"
    lapsed = "lapsed"
    restricted = "restricted"
    suppressed = "suppressed"


class Person(Shape):
    """A person as lists show them, with the columns picked from their facts.

    `label` is picked from name, then alias facts; `birth_date` and `death_date`
    are the earliest of the most precise `birthDate` and `deathDate` facts. A
    removed person whose facts were deleted has no label and only the years of
    their life dates. Everything else about a person is facts on their records.
    """

    id: int
    label: str | None
    birth_date: str | None
    death_date: str | None
    status: PersonStatus
    created_at: datetime
    updated_at: datetime
    changed_at: datetime
    records: list[RecordRead]


class PersonDetail(Person):
    """A person with their live facts across all their records, by property."""

    facts: FactsRead


class Body(Shape):
    """An institution positions sit in: a parliament, a ministry, a company.

    `territory_id` is the jurisdiction and `seat_id` where the body sits, when that
    differs; `parent_id` the body this one is part of. `body_type_code` is null until
    the body is aligned to a type.
    """

    id: int
    body_type_code: str | None
    territory_id: int
    seat_id: int | None
    parent_id: int | None
    label: str
    status: Status
    expected_size: int | None
    created_at: datetime
    updated_at: datetime
    changed_at: datetime
    records: list[RecordRead]


class BodyDetail(Body):
    facts: FactsRead


class Position(Shape):
    """An office people hold, the unit of exposure.

    `territory_id` is the territory that entrusts the function, independent of the
    body's (a diplomat sits in a body abroad). `position_type_code` is null until
    the position is aligned to a type; exposure derives from the alignment.
    """

    id: int
    position_type_code: str | None
    territory_id: int
    body_id: int | None
    label: str
    status: Status
    expected_size: int | None
    created_at: datetime
    updated_at: datetime
    changed_at: datetime
    records: list[RecordRead]


class PositionDetail(Position):
    facts: FactsRead


class Tenure(Shape):
    """One person holding one position for one term, the Occupancy of the export.

    `person` and `position` are the records the tenure was written with, and
    `person_id` and `position_id` the resources holding those records now, so a
    merge that moves the records moves the tenure. The date columns are picked from
    the tenure's Occupancy date facts, the earliest of the most precise values for a
    start and the latest for an end. `status` follows the dates where they tell and
    the holder's death, and stays `unknown` otherwise. `ended_on` is the date the
    tenure counts as over from, for retention: the end date, else the term end, else
    the declaration date, a death of the holder replacing any of them when earlier;
    null while nothing says it is over, or the date is still to come.
    """

    id: int
    person: RecordRef
    person_id: int | None
    position: RecordRef
    position_id: int | None
    start_date: str | None
    end_date: str | None
    term_start: str | None
    term_end: str | None
    declaration_date: str | None
    ended_on: str | None
    status: TenureStatus
    created_at: datetime
    updated_at: datetime
    changed_at: datetime
    records: list[RecordRead]


class TenureDetail(Tenure):
    facts: FactsRead


class TerritoryHit(Territory):
    """A territory as a reconcile query answers it, with its rank."""

    score: float


class BodyTypeHit(BodyType):
    score: float


class PositionTypeHit(PositionType):
    score: float


class PersonHit(Person):
    score: float


class BodyHit(Body):
    score: float


class PositionHit(Position):
    score: float


class WindowState(StrEnum):
    """What one rule says about a tenure on a given day."""

    exposed = "exposed"
    retained = "retained"
    lapsed = "lapsed"


class Discard(StrEnum):
    """The system rule that removes a person from exposure altogether."""

    dead = "dead"
    aged = "aged"
    minor = "minor"


class PositionExposure(Shape):
    """The rules, regimes and topics of a position; a historical one has no rules."""

    position: int
    status: Status
    rules: list[str]
    regimes: list[str]
    topics: list[str]


class RuleWindow(Shape):
    """What one rule says about a tenure on the day asked about.

    The regime requires treatment through `exposed_until` and permits it through
    `retained_until`; null is no end.
    """

    rule: str
    regime: str
    state: WindowState
    exposed_until: date | None
    retained_until: date | None


class Retention(Shape):
    """How long the data on a tenure is kept; `until` is null while it may be held."""

    rule: str
    until: date | None


class TenureExposure(Shape):
    """A tenure's windows under every rule of its position, and its retention.

    No windows when the position is historical or the tenure starts after `as_of`;
    no retention when no rule names a period, so the tenure keeps nobody.
    """

    tenure: int
    as_of: date
    position: PositionExposure
    status: TenureStatus
    ended_on: str | None
    windows: list[RuleWindow]
    retention: Retention | None


class RegimeExposure(Shape):
    """What one regime says about a person: exposed or retained, through `until`."""

    regime: str
    state: WindowState
    until: date | None


class PersonExposure(Shape):
    """The regimes that apply to a person on `as_of` and how long they are kept.

    `retained` is the exporter's keep test; `regimes` is narrowed by the regime
    filter and empty when a system rule discards the person.
    """

    person: int
    as_of: date
    discarded: Discard | None
    regimes: list[RegimeExposure]
    retained: bool
    retained_until: date | None
    tenures: list[TenureExposure]
