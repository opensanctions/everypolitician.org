"""The export: one person-centric stream of FollowTheMoney statements for zavod.

It walks the persons a regime exposes or retains, emits each one's occupancies and
the positions they name, and carries the PEP decisions as the topics and properties
customers filter on. Persons are read in batches, each batch's tenures, exposures
and facts in a few queries. zavod reads the whole dataset on every run, so the
stream is neither ordered nor built to be diffed, and a position held by several
people may go out more than once: a bounded index of recently emitted positions
suppresses most repeats without holding every position in memory.
"""

from collections import OrderedDict
from collections.abc import AsyncIterator, Sequence
from datetime import datetime

from followthemoney import model
from followthemoney.schema import Schema
from followthemoney.statement import Statement
from followthemoney.types import registry
from rigour.time import datetime_iso
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncConnection

from cadre.logic import dates
from cadre.logic.exposure import fold_person, positions_by_id, tenure_exposures
from cadre.logic.fact import live_facts_of
from cadre.logic.tenure import live_tenures_of_persons
from cadre.model import (
    DECIDED,
    Fact,
    Person,
    Position,
    Rank,
    Tenure,
    person_table,
    position_table,
    tenure_table,
)
from cadre.shapes.exposure import PersonExposure, TenureExposure, WindowState

DATASET = "everypolitician"
PEP_TOPIC = "role.pep"
# How many persons the export reads at once.
EXPORT_BATCH = 1000
# How many recently emitted positions the export remembers, to skip repeats.
POSITION_MEMORY = 100_000

PERSON = model.schemata["Person"]
OCCUPANCY = model.schemata["Occupancy"]
POSITION = model.schemata["Position"]


def entity_id(resource: str, resource_id: int) -> str:
    """Return the cadre ID of a resource, the entity ID of its statements."""
    return f"ep-{resource}-{resource_id}"


def exported_facts(schema: Schema, facts: Sequence[Fact]) -> list[Fact]:
    """Return the facts whose values go out.

    A value deprecated on the resource blocks every fact with that property and
    value, whoever wrote it and whatever its lang. A date that a more precise value
    of the same property refines is dropped, 1980 beside 1980-05-01, while one that
    disagrees stays.
    """
    blocked = {(f.property, f.value) for f in facts if f.rank == Rank.deprecated}
    kept = [f for f in facts if (f.property, f.value) not in blocked]
    refined: dict[str, set[str]] = {}
    for prop in {f.property for f in kept}:
        if schema.properties[prop].type == registry.date:
            values = [f.value for f in kept if f.property == prop]
            refined[prop] = set(dates.most_precise(values))
    return [
        f for f in kept if f.property not in refined or f.value in refined[f.property]
    ]


def canonical_id(schema: Schema, cadre_id: str, facts: Sequence[Fact]) -> str:
    """Return the QID of a resource with exactly one exported `wikidataId`, else its cadre ID.

    Resources sharing a QID merge in zavod, with their cadre IDs as its referents.
    """
    qids = {
        f.value for f in exported_facts(schema, facts) if f.property == "wikidataId"
    }
    return qids.pop() if len(qids) == 1 else cadre_id


def longest(values: Sequence[str | None]) -> str | None:
    present = [v for v in values if v]
    return max(present, key=len) if present else None


def fact_statements(
    schema: Schema,
    cadre_id: str,
    canonical: str,
    facts: Sequence[Fact],
    created_at: datetime,
    now: datetime,
) -> list[Statement]:
    """Turn a resource's live facts into statements, with each fact's source URL.

    Facts that make one statement, the same value from two records or authors, give
    it their longest `origin` and `original_value`. Its `first_seen` is the earliest
    `created_at` of those facts and of the resource.
    """
    grouped: dict[str, tuple[Statement, list[Fact]]] = {}
    for fact in exported_facts(schema, facts):
        claims = [(fact.property, fact.value, fact.lang)]
        if fact.source_url is not None:
            claims.append(("sourceUrl", fact.source_url, None))
        for prop, value, lang in claims:
            stmt = Statement(
                entity_id=cadre_id,
                canonical_id=canonical,
                prop=prop,
                schema=schema.name,
                value=value,
                dataset=DATASET,
                lang=lang,
            )
            key = str(stmt.id)
            if key not in grouped:
                grouped[key] = (stmt, [])
            grouped[key][1].append(fact)
    statements: list[Statement] = []
    for stmt, behind in grouped.values():
        stmt.origin = longest([f.origin for f in behind])
        if stmt.prop != "sourceUrl":
            stmt.original_value = longest([f.original_value for f in behind])
        first = min([created_at, *(f.created_at for f in behind)])
        stmt.first_seen = datetime_iso(first)
        stmt.last_seen = datetime_iso(now)
        statements.append(stmt)
    return statements


def generated(
    schema: Schema,
    cadre_id: str,
    canonical: str,
    prop: str,
    values: Sequence[str],
    created_at: datetime,
    now: datetime,
) -> list[Statement]:
    """Make statements cadre states itself rather than reads from a fact."""
    return [
        Statement(
            entity_id=cadre_id,
            canonical_id=canonical,
            prop=prop,
            schema=schema.name,
            value=value,
            dataset=DATASET,
            first_seen=datetime_iso(created_at),
            last_seen=datetime_iso(now),
        )
        for value in values
    ]


def person_statements(
    person: Person,
    canonical: str,
    exposure: PersonExposure,
    facts: Sequence[Fact],
    now: datetime,
) -> list[Statement]:
    """Return a Person's statements: its facts, `role.pep`, its regimes and its label."""
    cadre_id = entity_id(person_table.name, person.id)
    stmts = fact_statements(PERSON, cadre_id, canonical, facts, person.created_at, now)
    names = {s.value for s in stmts if s.prop == "name"}
    regimes = [r.regime for r in exposure.regimes]
    for prop, values in [
        ("topics", [PEP_TOPIC]),
        ("pepRegimeId", regimes),
        (
            "name",
            [] if person.label is None or person.label in names else [person.label],
        ),
    ]:
        stmts.extend(
            generated(PERSON, cadre_id, canonical, prop, values, person.created_at, now)
        )
    return stmts


def occupancy_statements(
    tenure: Tenure,
    exposure: TenureExposure,
    holder: str,
    post: str,
    facts: Sequence[Fact],
    now: datetime,
) -> list[Statement]:
    """Return an Occupancy's statements: its facts, its ends, status and live rules."""
    cadre_id = entity_id(tenure_table.name, tenure.id)
    stmts = fact_statements(
        OCCUPANCY, cadre_id, cadre_id, facts, tenure.created_at, now
    )
    rules = [w.rule for w in exposure.windows if w.state != WindowState.lapsed]
    for prop, values in [
        ("holder", [holder]),
        ("post", [post]),
        ("status", [tenure.status.value]),
        ("pepRuleId", rules),
    ]:
        stmts.extend(
            generated(
                OCCUPANCY, cadre_id, cadre_id, prop, values, tenure.created_at, now
            )
        )
    return stmts


def position_statements(
    position: Position,
    canonical: str,
    exposure: TenureExposure,
    facts: Sequence[Fact],
    now: datetime,
) -> list[Statement]:
    """Return a Position's statements: its facts, topics, rules and label."""
    cadre_id = entity_id(position_table.name, position.id)
    created = position.created_at
    stmts = fact_statements(POSITION, cadre_id, canonical, facts, created, now)
    names = {s.value for s in stmts if s.prop == "name"}
    for prop, values in [
        ("topics", exposure.position.topics),
        ("pepRuleId", exposure.position.rules),
        ("name", [] if position.label in names else [position.label]),
    ]:
        stmts.extend(
            generated(POSITION, cadre_id, canonical, prop, values, created, now)
        )
    return stmts


def remember(recent: OrderedDict[int, str], position_id: int, canonical: str) -> None:
    """Note an emitted position and its canonical ID, forgetting the oldest beyond the limit."""
    recent[position_id] = canonical
    if len(recent) > POSITION_MEMORY:
        recent.popitem(last=False)


async def exported_persons(
    conn: AsyncConnection, persons: Sequence[Person], now: datetime
) -> list[tuple[Person, PersonExposure, list[Tenure]]]:
    """Pick the persons of a batch the export keeps, with their exposure and tenures.

    A person is kept while exposed or retained under some regime and while their
    data is retained on the day. The second test matters because a rule with no
    `max_retention` retains its window forever while retention counts named periods
    only, so a lapsed person can still hold a retained window. It is computed here,
    not read from the status the sweep sets, so the export is right for its day
    whenever the sweep last ran. Their live tenures go along whatever their own
    exposure, unless the position end resolves to nothing.
    """
    as_of = now.date()
    held = await live_tenures_of_persons(conn, [p.id for p in persons])
    tenures = [t for ts in held.values() for t in ts]
    answered = {e.tenure: e for e in await tenure_exposures(conn, tenures, as_of)}
    kept: list[tuple[Person, PersonExposure, list[Tenure]]] = []
    for person in persons:
        own = [t for t in held.get(person.id, []) if t.id in answered]
        exposure = fold_person(person, [answered[t.id] for t in own], as_of)
        if exposure.regimes and exposure.retained:
            kept.append((person, exposure, own))
    return kept


async def export_batch(
    conn: AsyncConnection,
    persons: Sequence[Person],
    recent: OrderedDict[int, str],
    now: datetime,
) -> list[Statement]:
    """Return the statements of one batch of persons, their occupancies and positions."""
    kept = await exported_persons(conn, persons, now)
    tenures = {e.tenure: e for _, exposure, _ in kept for e in exposure.tenures}
    position_ids = {e.position.position for e in tenures.values()}
    # Snapshot what is remembered now: a position evicted while the batch runs was
    # not loaded below, and still counts as emitted.
    canonicals = {i: recent[i] for i in position_ids if i in recent}
    new_ids = sorted(position_ids - canonicals.keys())
    positions = await positions_by_id(conn, new_ids)
    person_facts = await live_facts_of(
        conn, person_table.name, [p.id for p, _, _ in kept]
    )
    tenure_facts = await live_facts_of(conn, tenure_table.name, sorted(tenures))
    position_facts = await live_facts_of(conn, position_table.name, new_ids)
    stmts: list[Statement] = []
    for person, exposure, own in kept:
        facts = person_facts.get(person.id, [])
        holder = canonical_id(PERSON, entity_id(person_table.name, person.id), facts)
        stmts.extend(person_statements(person, holder, exposure, facts, now))
        for tenure in own:
            answer = tenures[tenure.id]
            position_id = answer.position.position
            if position_id not in canonicals:
                position = positions[position_id]
                facts = position_facts.get(position_id, [])
                cadre_id = entity_id(position_table.name, position_id)
                canonical = canonical_id(POSITION, cadre_id, facts)
                stmts.extend(
                    position_statements(position, canonical, answer, facts, now)
                )
                canonicals[position_id] = canonical
                remember(recent, position_id, canonical)
            facts = tenure_facts.get(tenure.id, [])
            post = canonicals[position_id]
            stmts.extend(occupancy_statements(tenure, answer, holder, post, facts, now))
    return stmts


async def export_statements(
    conn: AsyncConnection, now: datetime
) -> AsyncIterator[Statement]:
    """Yield the whole export for the day of `now`, batch by batch.

    Restricted and suppressed persons are never read; the rest are kept or skipped
    by their exposure on the day.
    """
    recent: OrderedDict[int, str] = OrderedDict()
    after = 0
    while True:
        stmt = (
            select(person_table)
            .where(
                person_table.c.id > after,
                person_table.c.merged_into_id.is_(None),
                person_table.c.status.not_in([s.value for s in DECIDED]),
            )
            .order_by(person_table.c.id)
            .limit(EXPORT_BATCH)
        )
        persons = [Person(**row._mapping) for row in await conn.execute(stmt)]
        if not persons:
            return
        for statement in await export_batch(conn, persons, recent, now):
            yield statement
        after = persons[-1].id
