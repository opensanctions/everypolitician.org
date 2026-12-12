"""Exposure: what the regimes say about a position, a tenure and a person.

Five questions: which rules apply to a position; which apply to a tenure, and in what
state; which regimes apply to a person; and how long the data on a tenure and on a
person is kept. Under each regime a tenure's window follows that regime's text alone,
so a regime only tags a position and never decides what the data holds; retention
comes from the periods rules name, never from a null. The policy side, which rules
cover a type in a territory and which topics a type carries, is cached by world
version; the instance side reads a few picked columns per tenure and person. The pure
parts take rows and a day and no connection.
"""

from collections.abc import Sequence
from datetime import UTC, date, datetime, time, timedelta

from rigour.dates import prefix_interval, starts_after
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncConnection

from cadre.logic.tenure import live_tenures_of_person, resolve_ends
from cadre.logic.territory import territory_chain
from cadre.logic.world import cached_by_world
from cadre.model import (
    Level,
    Person,
    Position,
    Rule,
    Scope,
    Status,
    Tenure,
    Territory,
    body_table,
    body_type_table,
    position_table,
    position_type_rule_table,
    position_type_table,
    regime_table,
    rule_table,
)
from cadre.shapes.exposure import (
    Discard,
    PersonExposure,
    PositionExposure,
    RegimeExposure,
    Retention,
    RuleWindow,
    TenureExposure,
    WindowState,
)

IO_LEVELS = frozenset({Level.international, Level.supranational})

# Territories that lie within an issuer for scope purposes without being below it in
# the hierarchy. rigour links each EU member to `eu` by `see`, not `parent`, so a
# chain never reaches `eu`; whether rigour should carry the step is undecided.
EU_MEMBERS = (
    "at be bg hr cy cz dk ee fi fr de gr hu ie it lv lt lu mt nl pl pt ro sk si es se"
)
MEMBERS: dict[str, frozenset[str]] = {"eu": frozenset(EU_MEMBERS.split())}

ONE_DAY = timedelta(days=1)

# The system rules, above every regime.
AFTER_DEATH_YEARS = 10
MAX_AGE_YEARS = 120
MIN_AGE_YEARS = 18

LEVEL_TOPICS: dict[Level, str] = {
    Level.international: "gov.igo",
    Level.supranational: "gov.igo",
    Level.national: "gov.national",
    Level.regional: "gov.state",
    Level.subregional: "gov.state",
    Level.municipal: "gov.muni",
    Level.submunicipal: "gov.muni",
}


def today() -> date:
    return datetime.now(UTC).date()


def at_midnight(day: date) -> datetime:
    return datetime.combine(day, time.min, tzinfo=UTC)


def shift_years(day: date, years: int) -> date:
    """Move a day by whole years; the 29th of February lands on the 28th."""
    try:
        return day.replace(year=day.year + years)
    except ValueError:
        return day.replace(year=day.year + years, day=28)


def until(ended_on: str | None, days: int | None) -> date | None:
    """Return the last day of a period of `days` after a partial date, or None.

    None when there is no end to count from, or no period: either means no end.
    Zero days ends on the last day the partial date covers, so an `ended_on` of 2020
    holds through the 31st of December.
    """
    if ended_on is None or days is None:
        return None
    return (prefix_interval(ended_on).end + timedelta(days=days - 1)).date()


@cached_by_world
async def chain_of(conn: AsyncConnection, territory_id: int) -> tuple[Territory, ...]:
    """Return a territory and its ancestors, nearest first, cached by world version."""
    return tuple(await territory_chain(conn, territory_id))


def within(issuer: Territory, chain: Sequence[Territory]) -> bool:
    """Tell whether a territory, given as its chain, is the issuer or lies within it."""
    if any(t.id == issuer.id for t in chain):
        return True
    members = MEMBERS.get(issuer.code or "", frozenset())
    return any(t.code in members for t in chain)


def scope_holds(scope: Scope, issuer: Territory, chain: Sequence[Territory]) -> bool:
    """Tell whether a territory, given as its chain, is in a rule's scope.

    Domestic means the issuer entrusts the function: the territory is the issuer or
    lies within it at any depth, membership counted. Foreign is any other territory.
    An international organisation is told by the territory's level, not its chain.
    """
    match scope:
        case Scope.domestic:
            return within(issuer, chain)
        case Scope.foreign:
            return not within(issuer, chain)
        case Scope.io:
            return chain[0].level in IO_LEVELS
        case Scope.any:
            return True


def rule_covers(rule: Rule, issuer: Territory, chain: Sequence[Territory]) -> bool:
    """Tell whether a rule applies at a territory, given as its chain.

    The territory's level must be one the rule lists, its population must reach the
    rule's minimum when one is set (an unknown population does not), and the
    rule's scope must hold against the regime's issuer.
    """
    territory = chain[0]
    if territory.level not in rule.levels:
        return False
    if rule.min_population is not None and (
        territory.population is None or territory.population < rule.min_population
    ):
        return False
    return scope_holds(rule.scope, issuer, chain)


@cached_by_world
async def rules_for_position(
    conn: AsyncConnection, position_type_code: str | None, territory_id: int
) -> tuple[Rule, ...]:
    """Return the rules that apply to a position of this type in this territory.

    An unaligned position has none. Many positions share few (type, territory)
    pairs, so the answer is cached by world version.
    """
    if position_type_code is None:
        return ()
    chain = await chain_of(conn, territory_id)
    links = position_type_rule_table
    stmt = (
        select(rule_table, regime_table.c.issuer_id)
        .join(links, links.c.rule_code == rule_table.c.code)
        .join(regime_table, regime_table.c.code == rule_table.c.regime_code)
        .where(links.c.position_type_code == position_type_code)
        .order_by(rule_table.c.code)
    )
    rules: list[Rule] = []
    for row in await conn.execute(stmt):
        values = dict(row._mapping)
        issuer = (await chain_of(conn, values.pop("issuer_id")))[0]
        rule = Rule(**values)
        if rule_covers(rule, issuer, chain):
            rules.append(rule)
    return tuple(rules)


@cached_by_world
async def type_topics(
    conn: AsyncConnection, position_type_code: str
) -> tuple[str | None, tuple[str, ...]]:
    """Return a position type's body type code and topics, cached by world version."""
    table = position_type_table
    stmt = select(table.c.body_type_code, table.c.topics).where(
        table.c.code == position_type_code
    )
    row = (await conn.execute(stmt)).one()
    return row.body_type_code, tuple(row.topics)


@cached_by_world
async def body_type_topics(
    conn: AsyncConnection, body_type_code: str
) -> tuple[str, ...]:
    """Return a body type's topics, cached by world version."""
    stmt = select(body_type_table.c.topics).where(
        body_type_table.c.code == body_type_code
    )
    return tuple((await conn.execute(stmt)).scalar_one())


def position_topics(
    type_topics: Sequence[str], body_topics: Sequence[str], level: Level
) -> list[str]:
    """Combine the topics of a position's type, its body's type and its level."""
    return sorted({*type_topics, *body_topics, LEVEL_TOPICS[level]})


def rule_window(rule: Rule, ended_on: str | None, as_of: date) -> RuleWindow:
    """Say what one rule says about a tenure on a day, from its end alone.

    The regime requires treatment until `ended_on` plus `after_office_minimum` and
    permits it until `ended_on` plus `max_retention`; a null is no end, and a tenure
    without `ended_on` is required everywhere.
    """
    exposed_until = until(ended_on, rule.after_office_minimum)
    retained_until = until(ended_on, rule.max_retention)
    if exposed_until is None or exposed_until >= as_of:
        state = WindowState.exposed
    elif retained_until is None or retained_until >= as_of:
        state = WindowState.retained
    else:
        state = WindowState.lapsed
    return RuleWindow(
        rule=rule.code,
        regime=rule.regime_code,
        state=state,
        exposed_until=exposed_until,
        retained_until=retained_until,
    )


def started_by(tenure: Tenure, as_of: date) -> bool:
    """Tell whether a tenure has started on a day; one without a start date has."""
    return tenure.start_date is None or not starts_after(
        tenure.start_date, at_midnight(as_of)
    )


def tenure_windows(
    rules: Sequence[Rule], tenure: Tenure, as_of: date
) -> list[RuleWindow]:
    """Return one window per rule of the tenure's position; none before it starts."""
    if not started_by(tenure, as_of):
        return []
    return [rule_window(rule, tenure.ended_on, as_of) for rule in rules]


def tenure_retention(
    rules: Sequence[Rule], tenure: Tenure, as_of: date
) -> Retention | None:
    """Return how long the tenure's data is kept, by the longest named period.

    A rule names a period as its `after_office_minimum` or its `max_retention`, so
    retention never ends before any rule's minimum has run. None when no rule names
    either, or the tenure has not started: such a tenure keeps nobody in the export.
    """
    named = [
        (days, rule)
        for rule in rules
        for days in (rule.after_office_minimum, rule.max_retention)
        if days is not None
    ]
    if not named or not started_by(tenure, as_of):
        return None
    days, longest = min(named, key=lambda n: (-n[0], n[1].code))
    return Retention(rule=longest.code, until=until(tenure.ended_on, days))


def discard_reason(birth: str | None, death: str | None, as_of: date) -> Discard | None:
    """Return the system rule that discards a person on a day, if one does.

    Dead more than `AFTER_DEATH_YEARS` ago, born more than `MAX_AGE_YEARS` ago with
    no death date, or born less than `MIN_AGE_YEARS` ago.
    """
    if death is not None:
        if prefix_interval(death).end.date() <= shift_years(as_of, -AFTER_DEATH_YEARS):
            return Discard.dead
        return None
    if birth is None:
        return None
    if prefix_interval(birth).end.date() <= shift_years(as_of, -MAX_AGE_YEARS):
        return Discard.aged
    if prefix_interval(birth).start.date() > shift_years(as_of, -MIN_AGE_YEARS):
        return Discard.minor
    return None


def system_cutoff(birth: str | None, death: str | None) -> date | None:
    """Return the last day the system rules keep a person, from their life dates."""
    if death is not None:
        return (
            shift_years(prefix_interval(death).end.date(), AFTER_DEATH_YEARS) - ONE_DAY
        )
    if birth is not None:
        return shift_years(prefix_interval(birth).end.date(), MAX_AGE_YEARS) - ONE_DAY
    return None


def latest_end(ends: Sequence[date | None]) -> date | None:
    """Return the latest of several last days; None when any of them has no end."""
    dated: list[date] = []
    for end in ends:
        if end is None:
            return None
        dated.append(end)
    return max(dated)


def window_end(window: RuleWindow) -> date | None:
    """Return the last day a window holds in any state; None when it has no end."""
    return latest_end([window.exposed_until, window.retained_until])


def fold_regimes(windows: Sequence[RuleWindow]) -> list[RegimeExposure]:
    """Fold a person's windows into one state per regime; lapsed windows drop out."""
    by_regime: dict[str, list[RuleWindow]] = {}
    for window in windows:
        if window.state != WindowState.lapsed:
            by_regime.setdefault(window.regime, []).append(window)
    folded: list[RegimeExposure] = []
    for regime, held in sorted(by_regime.items()):
        exposed = any(w.state == WindowState.exposed for w in held)
        folded.append(
            RegimeExposure(
                regime=regime,
                state=WindowState.exposed if exposed else WindowState.retained,
                until=latest_end([window_end(w) for w in held]),
            )
        )
    return folded


def person_retention(
    retentions: Sequence[Retention], cutoff: date | None, as_of: date
) -> tuple[bool, date | None]:
    """Tell whether a person's data is kept on a day, and until when.

    The latest retention of their tenures, open while any tenure may still be held,
    cut by the system rules. The date is given even once it has passed.
    """
    if not retentions:
        return False, None
    latest = latest_end([r.until for r in retentions])
    held = latest is None or latest >= as_of
    if cutoff is not None:
        latest = cutoff if latest is None else min(latest, cutoff)
        held = held and cutoff >= as_of
    return held, latest


async def position_rules(conn: AsyncConnection, position: Position) -> tuple[Rule, ...]:
    """Return the rules covering a position; none when it is historical."""
    if position.status == Status.historical:
        return ()
    return await rules_for_position(
        conn, position.position_type_code, position.territory_id
    )


async def body_type_codes(
    conn: AsyncConnection, body_ids: Sequence[int]
) -> dict[int, str | None]:
    if not body_ids:
        return {}
    stmt = select(body_table.c.id, body_table.c.body_type_code).where(
        body_table.c.id.in_(body_ids)
    )
    return {row.id: row.body_type_code for row in await conn.execute(stmt)}


async def position_exposures(
    conn: AsyncConnection, positions: Sequence[Position]
) -> dict[int, PositionExposure]:
    """Answer the policy side for several positions, one query for their bodies."""
    types: dict[int, tuple[str | None, tuple[str, ...]]] = {}
    for position in positions:
        if position.position_type_code is not None:
            types[position.id] = await type_topics(conn, position.position_type_code)
    need_body = [
        p.body_id
        for p in positions
        if p.body_id is not None and types.get(p.id, (None, ()))[0] is None
    ]
    bodies = await body_type_codes(conn, need_body)
    answers: dict[int, PositionExposure] = {}
    for position in positions:
        body_type, topics = types.get(position.id, (None, ()))
        if body_type is None and position.body_id is not None:
            body_type = bodies.get(position.body_id)
        body_topics = (
            () if body_type is None else await body_type_topics(conn, body_type)
        )
        level = (await chain_of(conn, position.territory_id))[0].level
        rules = await position_rules(conn, position)
        answers[position.id] = PositionExposure(
            position=position.id,
            status=position.status,
            rules=[r.code for r in rules],
            regimes=sorted({r.regime_code for r in rules}),
            topics=position_topics(topics, body_topics, level),
        )
    return answers


async def position_exposure(
    conn: AsyncConnection, position: Position
) -> PositionExposure:
    """Answer the first question for one position: its rules, regimes and topics."""
    return (await position_exposures(conn, [position]))[position.id]


async def positions_by_id(
    conn: AsyncConnection, ids: Sequence[int]
) -> dict[int, Position]:
    if not ids:
        return {}
    stmt = select(position_table).where(position_table.c.id.in_(ids))
    return {row.id: Position(**row._mapping) for row in await conn.execute(stmt)}


async def tenure_exposures(
    conn: AsyncConnection, tenures: Sequence[Tenure], as_of: date
) -> list[TenureExposure]:
    """Answer the windows and retention of several tenures for a day.

    Their ends resolve in two queries and their positions in one; a tenure whose
    position end resolves to nothing is left out.
    """
    ends = await resolve_ends(conn, tenures)
    position_ids = sorted({p for _, p in ends.values() if p is not None})
    positions = await positions_by_id(conn, position_ids)
    exposures = await position_exposures(conn, list(positions.values()))
    answers: list[TenureExposure] = []
    for tenure in tenures:
        position_id = ends[tenure.id][1]
        if position_id is None or position_id not in positions:
            continue
        rules = await position_rules(conn, positions[position_id])
        answers.append(
            TenureExposure(
                tenure=tenure.id,
                as_of=as_of,
                position=exposures[position_id],
                status=tenure.status,
                ended_on=tenure.ended_on,
                windows=tenure_windows(rules, tenure, as_of),
                retention=tenure_retention(rules, tenure, as_of),
            )
        )
    return answers


async def tenure_exposure(
    conn: AsyncConnection, tenure: Tenure, as_of: date
) -> TenureExposure | None:
    """Answer one tenure's windows and retention; None when its position is unresolved."""
    answers = await tenure_exposures(conn, [tenure], as_of)
    return answers[0] if answers else None


async def person_exposure(
    conn: AsyncConnection,
    person: Person,
    as_of: date,
    regimes: Sequence[str] | None = None,
) -> PersonExposure:
    """Answer which regimes apply to a person on a day and how long they are kept.

    `regimes` narrows the folded regimes and nothing else; retention runs over every
    rule. A discarded person has no regimes and is not retained.
    """
    tenures = await live_tenures_of_person(conn, person.id)
    exposures = await tenure_exposures(conn, tenures, as_of)
    return fold_person(person, exposures, as_of, regimes)


def fold_person(
    person: Person,
    exposures: Sequence[TenureExposure],
    as_of: date,
    regimes: Sequence[str] | None = None,
) -> PersonExposure:
    """Answer a person's exposure from their tenures' exposures, already read.

    For readers that answer the tenures of many persons at once, as the export does.
    """
    discarded = discard_reason(person.birth_date, person.death_date, as_of)
    if discarded is not None:
        folded: list[RegimeExposure] = []
        retained, retained_until = False, None
    else:
        windows = [
            w
            for e in exposures
            for w in e.windows
            if not regimes or w.regime in regimes
        ]
        folded = fold_regimes(windows)
        retentions = [e.retention for e in exposures if e.retention is not None]
        cutoff = system_cutoff(person.birth_date, person.death_date)
        retained, retained_until = person_retention(retentions, cutoff, as_of)
    return PersonExposure(
        person=person.id,
        as_of=as_of,
        discarded=discarded,
        regimes=folded,
        retained=retained,
        retained_until=retained_until,
        tenures=list(exposures),
    )
