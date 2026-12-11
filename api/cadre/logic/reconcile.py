"""The reconcile index: what a candidate lookup searches, and the lookup itself.

One row per live resource holds its names, record keys and the labels of its
neighbours as a weighted tsvector, its own territories, and its neighbours as
`resource:id` strings. A resource's write refreshes its own row; the `reprocess`
sweep refreshes rows whose resource or neighbours changed since they were indexed.
Text is folded here, the same way on both sides, so Postgres only ever sees
lower-case ASCII tokens under the `simple` configuration.
"""

import re
from collections.abc import Awaitable, Callable, Collection, Mapping, Sequence
from typing import Any, NamedTuple

from followthemoney import model
from followthemoney.types import registry
from rigour.text import ascii_text
from rigour.text.normalize import Normalize, normalize
from sqlalchemy import (
    Column,
    ColumnElement,
    RowMapping,
    Select,
    Table,
    Text,
    case,
    cast,
    func,
    literal_column,
    or_,
    select,
)
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncConnection

from cadre.exc import InvalidWrite, NotFound
from cadre.keys import NAMESPACE_EP
from cadre.logic.coded import drop_index_row, noun
from cadre.logic.fact import SCHEMATA, fact_values
from cadre.model import (
    PersonStatus,
    body_table,
    body_type_table,
    person_table,
    position_table,
    position_type_table,
    reconcile_table,
    record_table,
    tenure_table,
    territory_table,
)
from cadre.shapes.reconcile import CodedReconcileQuery, Match, ReconcileQuery

SWEEP_BATCH = 1000
# A candidate linked to a neighbour the query names ranks this much higher. A factor,
# not a term, so a weak name match with the right neighbour does not outrank every
# strong name match.
ADJACENT_BOOST = 2.0
FOLD = Normalize.CASEFOLD | Normalize.NAME
TOKEN = re.compile(r"[^a-z0-9]+")
# Folding would glue the parts of a type code: `government.head` has two words.
SEPARATORS = str.maketrans("._", "  ")
# The weights of each part of a row's text, from strongest to weakest.
Weighted = Mapping[str, Sequence[str]]


def fold(text: str) -> list[str]:
    """Reduce text to the lower-case ASCII tokens the index holds and queries match."""
    folded = normalize(text.translate(SEPARATORS), FOLD)
    if folded is None:
        return []
    return [t for t in TOKEN.split(ascii_text(folded).lower()) if t]


def tsquery(terms: Sequence[str], match: Match) -> str:
    """Build the query text: every term a prefix, combined by `match`."""
    joiner = " & " if match == Match.all else " | "
    return joiner.join(f"{term}:*" for term in dict.fromkeys(terms))


def weighted(parts: Weighted) -> ColumnElement[Any]:
    """Build the tsvector expression of a row from its texts by weight."""
    vector: ColumnElement[Any] | None = None
    for weight, texts in parts.items():
        tokens = [token for text in texts for token in fold(text)]
        if not tokens:
            continue
        # The weight is a `"char"`, which a bound string parameter never becomes.
        part = func.setweight(
            func.to_tsvector("simple", " ".join(tokens)), literal_column(f"'{weight}'")
        )
        vector = part if vector is None else vector.op("||")(part)
    return func.to_tsvector("simple", "") if vector is None else vector


def adjacent_ref(resource: str, key: int | str) -> str:
    return f"{resource}:{key}"


async def upsert_row(
    conn: AsyncConnection,
    resource: str,
    key: str,
    parts: Weighted,
    territory_ids: Collection[int],
    adjacent: Collection[str],
) -> None:
    stmt = insert(reconcile_table).values(
        resource=resource,
        key=key,
        text=weighted(parts),
        territory_ids=sorted(set(territory_ids)),
        adjacent=sorted(set(adjacent)),
    )
    stmt = stmt.on_conflict_do_update(
        index_elements=[reconcile_table.c.resource, reconcile_table.c.key],
        set_={
            "text": stmt.excluded.text,
            "territory_ids": stmt.excluded.territory_ids,
            "adjacent": stmt.excluded.adjacent,
            "indexed_at": func.now(),
        },
    )
    await conn.execute(stmt)


async def live_row(
    conn: AsyncConnection, table: Table, resource_id: int
) -> RowMapping | None:
    """Return the row of a record-addressed resource, or None if gone or merged away."""
    stmt = select(table).where(
        table.c.id == resource_id, table.c.merged_into_id.is_(None)
    )
    row = (await conn.execute(stmt)).one_or_none()
    return None if row is None else row._mapping


async def coded_row(
    conn: AsyncConnection, table: Table, code: str
) -> RowMapping | None:
    row = (await conn.execute(select(table).where(table.c.code == code))).one_or_none()
    return None if row is None else row._mapping


async def label_of(
    conn: AsyncConnection, table: Table, key: int | str | None
) -> list[str]:
    """Return the label of the row with the id or code, as a list of none or one."""
    if key is None:
        return []
    column = table.c.id if isinstance(key, int) else table.c.code
    label = await conn.scalar(select(table.c.label).where(column == key))
    return [] if label is None else [label]


async def record_keys(
    conn: AsyncConnection, resource: str, resource_id: int
) -> list[str]:
    """Return the keys of a resource's records, except its own serial id."""
    stmt = select(record_table.c.key).where(
        record_table.c.resource == resource,
        record_table.c.resource_id == resource_id,
        record_table.c.namespace != NAMESPACE_EP,
    )
    return list((await conn.scalars(stmt)).all())


class Names(NamedTuple):
    names: list[str]
    others: list[str]


def name_values(resource: str, facts: Mapping[str, Sequence[str]]) -> Names:
    """Split a resource's facts into its names and its other name-type values.

    Every name-type property of the resource's schemata counts (`alias`, `weakAlias`,
    `previousName`, `abbreviation`): a job may write any of them, and each is a name
    of the thing. Identifiers stay out, since the record keys already cover them.
    """
    names: list[str] = []
    others: list[str] = []
    for prop, found in facts.items():
        for schema_name in SCHEMATA[resource]:
            schema = model.get(schema_name)
            if schema is None or prop not in schema.properties:
                continue
            if schema.properties[prop].type == registry.name:
                (names if prop == "name" else others).extend(str(v) for v in found)
            break
    return Names(names, others)


class Held(NamedTuple):
    position_id: int
    label: str
    territory_id: int


async def positions_held(conn: AsyncConnection, person_id: int) -> list[Held]:
    """List the live positions a person's live tenures name, whatever their status.

    A past holder is still a signal for reconciliation.
    """
    tenure, position = tenure_table, position_table
    persons = record_table.alias("persons")
    positions = record_table.alias("positions")
    stmt = (
        select(position.c.id, position.c.label, position.c.territory_id)
        .distinct()
        .select_from(
            tenure.join(
                persons,
                (persons.c.resource == person_table.name)
                & (persons.c.namespace == tenure.c.person_namespace)
                & (persons.c.key == tenure.c.person_key),
            )
            .join(
                positions,
                (positions.c.resource == position.name)
                & (positions.c.namespace == tenure.c.position_namespace)
                & (positions.c.key == tenure.c.position_key),
            )
            .join(position, position.c.id == positions.c.resource_id)
        )
        .where(
            persons.c.resource_id == person_id,
            tenure.c.merged_into_id.is_(None),
            position.c.merged_into_id.is_(None),
        )
        .order_by(position.c.id)
    )
    return [Held(*row) for row in await conn.execute(stmt)]


async def index_person(conn: AsyncConnection, person_id: int) -> None:
    """Refresh a person's index row, or drop it if the person is gone or merged away.

    A slimmed person, who has no label, is not indexed: there is nothing left to
    reconcile against, and jobs reach them by their records. Nor is a restricted
    person, whose data is kept but not used.
    """
    resource = person_table.name
    row = await live_row(conn, person_table, person_id)
    if row is None or row["label"] is None or row["status"] == PersonStatus.restricted:
        await drop_index_row(conn, resource, str(person_id))
        return
    facts = await fact_values(conn, resource, person_id)
    named = name_values(resource, facts)
    held = await positions_held(conn, person_id)
    parts = {
        "A": [row["label"], *named.names]
        + await record_keys(conn, resource, person_id),
        "B": named.others,
        "D": [h.label for h in held],
    }
    adjacent = [adjacent_ref(position_table.name, h.position_id) for h in held]
    await upsert_row(
        conn, resource, str(person_id), parts, [h.territory_id for h in held], adjacent
    )


async def index_position(conn: AsyncConnection, position_id: int) -> None:
    """Refresh a position's index row, or drop it if the position is gone or merged."""
    resource = position_table.name
    row = await live_row(conn, position_table, position_id)
    if row is None:
        await drop_index_row(conn, resource, str(position_id))
        return
    facts = await fact_values(conn, resource, position_id)
    named = name_values(resource, facts)
    body_id, type_code = row["body_id"], row["position_type_code"]
    parts = {
        "A": [row["label"], *named.names]
        + await record_keys(conn, resource, position_id),
        "B": named.others,
        "D": await label_of(conn, body_table, body_id)
        + await label_of(conn, position_type_table, type_code),
    }
    adjacent: list[str] = []
    if body_id is not None:
        adjacent.append(adjacent_ref(body_table.name, body_id))
    if type_code is not None:
        adjacent.append(adjacent_ref(position_type_table.name, type_code))
    await upsert_row(
        conn, resource, str(position_id), parts, [row["territory_id"]], adjacent
    )


async def index_body(conn: AsyncConnection, body_id: int) -> None:
    """Refresh a body's index row, or drop it if the body is gone or merged away."""
    resource = body_table.name
    row = await live_row(conn, body_table, body_id)
    if row is None:
        await drop_index_row(conn, resource, str(body_id))
        return
    facts = await fact_values(conn, resource, body_id)
    named = name_values(resource, facts)
    parent_id, type_code = row["parent_id"], row["body_type_code"]
    positions = select(position_table.c.id, position_table.c.label).where(
        position_table.c.body_id == body_id, position_table.c.merged_into_id.is_(None)
    )
    held = [(r.id, r.label) for r in await conn.execute(positions)]
    parts = {
        "A": [row["label"], *named.names] + await record_keys(conn, resource, body_id),
        "B": named.others,
        "D": await label_of(conn, body_table, parent_id)
        + await label_of(conn, body_type_table, type_code)
        + [label for _, label in held],
    }
    adjacent = [adjacent_ref(position_table.name, id) for id, _ in held]
    if parent_id is not None:
        adjacent.append(adjacent_ref(body_table.name, parent_id))
    if type_code is not None:
        adjacent.append(adjacent_ref(body_type_table.name, type_code))
    await upsert_row(
        conn, resource, str(body_id), parts, [row["territory_id"]], adjacent
    )


async def index_territory(conn: AsyncConnection, territory_id: int) -> None:
    """Refresh a territory's index row, or drop it if the territory is merged away."""
    resource = territory_table.name
    row = await live_row(conn, territory_table, territory_id)
    if row is None:
        await drop_index_row(conn, resource, str(territory_id))
        return
    facts = await fact_values(conn, resource, territory_id)
    named = name_values(resource, facts)
    parent_id = row["parent_id"]
    codes = [] if row["code"] is None else [row["code"]]
    parts = {
        "A": [row["label"], *named.names]
        + await record_keys(conn, resource, territory_id),
        "B": codes + named.others,
        "D": await label_of(conn, territory_table, parent_id),
    }
    adjacent: list[str] = []
    if parent_id is not None:
        adjacent.append(adjacent_ref(resource, parent_id))
    await upsert_row(conn, resource, str(territory_id), parts, [territory_id], adjacent)


async def index_coded(
    conn: AsyncConnection, table: Table, code: str, aligned: Column[str | None]
) -> None:
    """Refresh a type's row from its own texts and the labels of what is aligned to it.

    The aligned labels are examples of the type in all but origin, so they rank with
    the type's own label and examples rather than as neighbours.
    """
    row = await coded_row(conn, table, code)
    if row is None:
        await drop_index_row(conn, table.name, code)
        return
    labels = select(aligned.table.c.label).where(
        aligned == code, aligned.table.c.merged_into_id.is_(None)
    )
    examples = list((await conn.scalars(labels)).all())
    parts = {
        "A": [row["label"], code, *row["examples"], *examples],
        "C": [] if row["description"] is None else [row["description"]],
    }
    await upsert_row(conn, table.name, code, parts, [], [])


async def index_body_type(conn: AsyncConnection, code: str) -> None:
    """Refresh a body type's index row, or drop it if the type is gone."""
    await index_coded(conn, body_type_table, code, body_table.c.body_type_code)


async def index_position_type(conn: AsyncConnection, code: str) -> None:
    """Refresh a position type's index row, or drop it if the type is gone."""
    aligned = position_table.c.position_type_code
    await index_coded(conn, position_type_table, code, aligned)


class Hit(NamedTuple):
    key: str
    score: float


async def like_terms(
    conn: AsyncConnection, resource: str, key: str
) -> tuple[list[str], list[str]]:
    """Return a row's own name tokens and its neighbours, to query for its doubles.

    Only the names and keys (weights A and B) count; a neighbour's label is not the
    resource's own name.
    """
    table = reconcile_table
    own = func.tsvector_to_array(
        func.ts_filter(table.c.text, literal_column("'{a,b}'"))
    )
    stmt = select(own, table.c.adjacent).where(
        table.c.resource == resource, table.c.key == key
    )
    row = (await conn.execute(stmt)).one_or_none()
    if row is None:
        return [], []
    return list(row[0]), list(row[1])


async def reconcile(
    conn: AsyncConnection,
    resource: str,
    names: Sequence[str],
    *,
    match: Match = Match.any,
    territory_ids: Collection[int] = (),
    adjacent: Collection[str] = (),
    like: str | None = None,
    limit: int,
    offset: int,
) -> tuple[list[Hit], int]:
    """Rank the resources of one type against names and context; returns a page.

    The names are folded into prefix terms. A given territory set is a hard filter
    that rows without territories pass. Neighbours in `adjacent` boost the rank.
    `like` adds a row's own names and neighbours to the query and leaves it out.
    """
    table = reconcile_table
    terms = [term for name in names for term in fold(name)]
    refs = list(adjacent)
    conditions: list[ColumnElement[bool]] = [table.c.resource == resource]
    if like is not None:
        own_terms, own_refs = await like_terms(conn, resource, like)
        terms += own_terms
        refs += own_refs
        conditions.append(table.c.key != like)
    if not terms:
        msg = "Nothing to search for: give names, or a resource to find the likes of"
        raise InvalidWrite(msg, loc=("body", "names"))
    query = func.to_tsquery("simple", tsquery(terms, match))
    conditions.append(table.c.text.op("@@")(query))
    if territory_ids:
        conditions.append(
            or_(
                func.cardinality(table.c.territory_ids) == 0,
                table.c.territory_ids.overlap(sorted(set(territory_ids))),
            )
        )
    score: ColumnElement[float] = func.ts_rank_cd(table.c.text, query)
    if refs:
        boosted = table.c.adjacent.overlap(sorted(set(refs)))
        score = score * case((boosted, ADJACENT_BOOST), else_=1.0)
    count = select(func.count()).select_from(table).where(*conditions)
    total = await conn.scalar(count)
    scored = score.label("score")
    stmt = (
        select(table.c.key, scored)
        .where(*conditions)
        .order_by(scored.desc(), table.c.key)
        .limit(limit)
        .offset(offset)
    )
    hits = [Hit(row.key, float(row.score)) for row in await conn.execute(stmt)]
    return hits, total or 0


Scores = dict[str, float]


async def reconcile_rows(
    conn: AsyncConnection,
    table: Table,
    query: ReconcileQuery,
    territory_ids: Collection[int],
    like: str | None,
) -> tuple[list[RowMapping], Scores, int]:
    """Run a query for a record-addressed resource and load the rows it ranks."""
    hits, total = await reconcile(
        conn,
        table.name,
        query.names,
        match=query.match,
        territory_ids=territory_ids,
        adjacent=query.adjacent,
        like=like,
        limit=query.limit,
        offset=query.offset,
    )
    rows = await rows_in_order(conn, table, [hit.key for hit in hits])
    return rows, {hit.key: hit.score for hit in hits}, total


async def reconcile_coded_rows(
    conn: AsyncConnection, table: Table, query: CodedReconcileQuery
) -> tuple[list[RowMapping], Scores, int]:
    """Run a query for a reference resource and load the rows it ranks."""
    if query.like is not None and await coded_row(conn, table, query.like) is None:
        msg = f"No {noun(table)} with code {query.like!r}"
        raise NotFound(msg, loc=("body", "like"))
    hits, total = await reconcile(
        conn,
        table.name,
        query.names,
        match=query.match,
        like=query.like,
        limit=query.limit,
        offset=query.offset,
    )
    rows = await coded_rows_in_order(conn, table, [hit.key for hit in hits])
    return rows, {hit.key: hit.score for hit in hits}, total


async def rows_in_order(
    conn: AsyncConnection, table: Table, keys: Sequence[str]
) -> list[RowMapping]:
    """Load the rows the hits name, by id, in the order of the hits."""
    ids = [int(key) for key in keys]
    stmt = select(table).where(table.c.id.in_(ids))
    rows = {row.id: row._mapping for row in await conn.execute(stmt)}
    return [rows[id] for id in ids if id in rows]


async def coded_rows_in_order(
    conn: AsyncConnection, table: Table, codes: Sequence[str]
) -> list[RowMapping]:
    """Load the rows the hits name, by code, in the order of the hits."""
    stmt = select(table).where(table.c.code.in_(codes))
    rows = {row.code: row._mapping for row in await conn.execute(stmt)}
    return [rows[code] for code in codes if code in rows]


def index_join(table: Table, key: Column[Any]) -> Any:
    """Join a resource table to its index rows, which may be missing."""
    index = reconcile_table
    return table.outerjoin(
        index, (index.c.resource == table.name) & (index.c.key == cast(key, Text))
    )


def stale(table: Table, *neighbours: ColumnElement[bool]) -> ColumnElement[bool]:
    """Tell whether a row is missing, or older than its resource or a neighbour."""
    index = reconcile_table
    conditions = [
        index.c.key.is_(None),
        table.c.changed_at > index.c.indexed_at,
        *neighbours,
    ]
    return or_(*conditions)


def stale_persons() -> Select[int]:
    person, tenure, position, index = (
        person_table,
        tenure_table,
        position_table,
        reconcile_table,
    )
    persons = record_table.alias("persons")
    positions = record_table.alias("positions")
    named = tenure.join(
        persons,
        (persons.c.resource == person.name)
        & (persons.c.namespace == tenure.c.person_namespace)
        & (persons.c.key == tenure.c.person_key),
    )
    tenure_changed = (
        select(tenure.c.id)
        .select_from(named)
        .where(
            persons.c.resource_id == person.c.id,
            tenure.c.merged_into_id.is_(None),
            tenure.c.changed_at > index.c.indexed_at,
        )
        .exists()
    )
    position_changed = (
        select(tenure.c.id)
        .select_from(
            named.join(
                positions,
                (positions.c.resource == position.name)
                & (positions.c.namespace == tenure.c.position_namespace)
                & (positions.c.key == tenure.c.position_key),
            ).join(position, position.c.id == positions.c.resource_id)
        )
        .where(
            persons.c.resource_id == person.c.id,
            tenure.c.merged_into_id.is_(None),
            position.c.changed_at > index.c.indexed_at,
        )
        .exists()
    )
    return (
        select(person.c.id)
        .select_from(index_join(person, person.c.id))
        .where(
            person.c.merged_into_id.is_(None),
            person.c.label.is_not(None),
            person.c.status != PersonStatus.restricted.value,
            stale(person, tenure_changed, position_changed),
        )
    )


def stale_positions() -> Select[int]:
    position, index = position_table, reconcile_table
    body = body_table.alias("body")
    position_type = position_type_table.alias("position_type")
    joined = (
        index_join(position, position.c.id)
        .outerjoin(body, body.c.id == position.c.body_id)
        .outerjoin(position_type, position_type.c.code == position.c.position_type_code)
    )
    return (
        select(position.c.id)
        .select_from(joined)
        .where(
            position.c.merged_into_id.is_(None),
            stale(
                position,
                body.c.changed_at > index.c.indexed_at,
                position_type.c.changed_at > index.c.indexed_at,
            ),
        )
    )


def stale_bodies() -> Select[int]:
    body, position, index = body_table, position_table, reconcile_table
    parent = body_table.alias("parent")
    body_type = body_type_table.alias("body_type")
    joined = (
        index_join(body, body.c.id)
        .outerjoin(parent, parent.c.id == body.c.parent_id)
        .outerjoin(body_type, body_type.c.code == body.c.body_type_code)
    )
    position_changed = (
        select(position.c.id)
        .where(
            position.c.body_id == body.c.id,
            position.c.merged_into_id.is_(None),
            position.c.changed_at > index.c.indexed_at,
        )
        .exists()
    )
    return (
        select(body.c.id)
        .select_from(joined)
        .where(
            body.c.merged_into_id.is_(None),
            stale(
                body,
                parent.c.changed_at > index.c.indexed_at,
                body_type.c.changed_at > index.c.indexed_at,
                position_changed,
            ),
        )
    )


def stale_territories() -> Select[int]:
    territory, index = territory_table, reconcile_table
    parent = territory_table.alias("parent")
    joined = index_join(territory, territory.c.id).outerjoin(
        parent, parent.c.id == territory.c.parent_id
    )
    return (
        select(territory.c.id)
        .select_from(joined)
        .where(
            territory.c.merged_into_id.is_(None),
            stale(territory, parent.c.changed_at > index.c.indexed_at),
        )
    )


def stale_coded(table: Table, aligned: Column[str | None]) -> Select[str]:
    index = reconcile_table
    aligned_changed = (
        select(aligned)
        .where(
            aligned == table.c.code,
            aligned.table.c.merged_into_id.is_(None),
            aligned.table.c.changed_at > index.c.indexed_at,
        )
        .exists()
    )
    return (
        select(table.c.code)
        .select_from(index_join(table, table.c.code))
        .where(stale(table, aligned_changed))
    )


async def reindex[K: (int, str)](
    conn: AsyncConnection,
    key: Column[K],
    stale_keys: Select[K],
    index: Callable[[AsyncConnection, K], Awaitable[None]],
    after: K,
) -> int:
    """Index every key the select names, in key order and in batches; returns the count."""
    done = 0
    while True:
        stmt = stale_keys.where(key > after).order_by(key).limit(SWEEP_BATCH)
        keys: list[K] = [row[0] for row in await conn.execute(stmt)]
        if not keys:
            return done
        for value in keys:
            await index(conn, value)
            done += 1
        after = keys[-1]


async def reindex_stale(conn: AsyncConnection) -> int:
    """Refresh every index row that is missing or behind its resource or neighbours.

    For `cadre reprocess`: a write refreshes only the row of the resource it writes,
    so a renamed position reaches its holders' rows, and a renamed body its
    positions', only here. Returns how many rows were refreshed.
    """
    done = 0
    done += await reindex(
        conn, territory_table.c.id, stale_territories(), index_territory, 0
    )
    done += await reindex(
        conn,
        body_type_table.c.code,
        stale_coded(body_type_table, body_table.c.body_type_code),
        index_body_type,
        "",
    )
    done += await reindex(
        conn,
        position_type_table.c.code,
        stale_coded(position_type_table, position_table.c.position_type_code),
        index_position_type,
        "",
    )
    done += await reindex(conn, body_table.c.id, stale_bodies(), index_body, 0)
    done += await reindex(
        conn, position_table.c.id, stale_positions(), index_position, 0
    )
    done += await reindex(conn, person_table.c.id, stale_persons(), index_person, 0)
    return done
