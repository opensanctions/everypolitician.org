"""Facts: per-property values of a resource, attached to one of its records.

Writes are inline with a resource write and only ever add. A fact's identity is its
claim, the property, value and lang, within a record and author; its support, the
source URL, origin, rank and original value, is refreshed in place when the claim is
sent again, and anything else is a new row. Retiring is a separate call that sets
`deleted_at` and keeps the row, and needs `write` on the fact's resource. Whether
some may retire only their own facts is deferred.
"""

from collections import defaultdict
from collections.abc import Callable, Mapping, Sequence
from typing import Any

from followthemoney import model
from followthemoney.property import Property
from followthemoney.types import registry
from rigour.langs import LangStr
from sqlalchemy import (
    ColumnElement,
    RowMapping,
    Table,
    and_,
    delete,
    func,
    insert,
    select,
    tuple_,
    update,
)
from sqlalchemy.ext.asyncio import AsyncConnection

from cadre.authz import Action, Authz, Resource
from cadre.exc import InvalidWrite, NotFound
from cadre.logic.coded import differs
from cadre.logic.operation import Operation
from cadre.logic.record import (
    get_record,
    get_resource,
    mark_changed,
    save_resource,
    update_resource,
)
from cadre.model import (
    Fact,
    Rank,
    body_table,
    fact_table,
    person_table,
    position_table,
    record_table,
    tenure_table,
    territory_table,
)
from cadre.shapes.common import RecordRef
from cadre.shapes.fact import FactRead, FactsRead, FactsWrite, RecordFactRead

# The FtM schemata whose properties a resource's facts may use, tried in order.
SCHEMATA: dict[str, list[str]] = {
    territory_table.name: ["Territory"],
    body_table.name: ["Organization", "Company"],
    position_table.name: ["Position"],
    person_table.name: ["Person"],
    tenure_table.name: ["Occupancy"],
}
TABLES: dict[str, Table] = {
    t.name: t
    for t in (territory_table, body_table, position_table, person_table, tenure_table)
}
# Properties cadre derives itself, each with the field of the write that feeds it; a
# write may not assert them.
DERIVED: dict[str, dict[str, str]] = {
    position_table.name: {"country": "territory", "subnationalArea": "territory"},
}
# Within one record and author, a fact is the same fact when these match.
IDENTITY = ("property", "value", "lang")
# The evidence behind a claim, replaced by what the latest write of the claim sends.
SUPPORT = ("original_value", "source_url", "origin", "rank")


def get_property(resource: str, name: str) -> Property:
    """Return the FtM property a fact of the resource may use, or raise."""
    loc = ("body", "facts", name)
    source = DERIVED.get(resource, {}).get(name)
    if source is not None:
        msg = f"Property {name!r} of a {resource} is derived; set `{source}` instead"
        raise InvalidWrite(msg, loc=loc)
    for schema_name in SCHEMATA[resource]:
        schema = model.get(schema_name)
        prop = None if schema is None else schema.get(name)
        if prop is None or prop.stub:
            continue
        if prop.type == registry.entity:
            msg = f"Property {name!r} is a relation, which is not a fact"
            raise InvalidWrite(msg, loc=loc)
        return prop
    raise InvalidWrite(f"No property {name!r} on a {resource}", loc=loc)


def clean_facts(resource: str, facts: FactsWrite) -> list[dict[str, Any]]:
    """Check and clean the facts of a write into column values, rejecting it whole.

    `original_value` is the value as sent unless the fact gives one, and null when it
    equals the cleaned value, so it only marks values that cleaning changed.
    """
    rows: list[dict[str, Any]] = []
    for name, values in facts.items():
        prop = get_property(resource, name)
        for i, fact in enumerate(values):
            if fact.rank == Rank.derived:
                msg = "Rank 'derived' is cadre's own; a write may not send it"
                raise InvalidWrite(msg, loc=("body", "facts", name, i))
            cleaned = prop.type.clean(fact.value, format=prop.format)
            if cleaned is None:
                msg = f"Not a valid {prop.type.name} for {name!r}: {fact.value!r}"
                raise InvalidWrite(msg, loc=("body", "facts", name, i))
            original = fact.original_value or fact.value
            rows.append(
                {
                    "property": name,
                    "value": cleaned,
                    "original_value": None if original == cleaned else original,
                    "lang": fact.lang,
                    "source_url": fact.source_url,
                    "origin": fact.origin,
                    "rank": fact.rank.value,
                }
            )
    return rows


async def add_facts(
    conn: AsyncConnection,
    record: dict[str, str],
    rows: Sequence[dict[str, Any]],
    author: int,
) -> bool:
    """Add facts to a record; returns whether any was new or took new support.

    A claim already live with the same support is bumped, one with other support
    takes the support sent, and the rest are inserted. The first of several rows
    with one claim in a write counts. Set-based where it matters: a job sending
    hundreds of names per resource costs three queries a write, plus one per claim
    whose support changed.
    """
    columns = [fact_table.c[name] for name in IDENTITY + SUPPORT]
    stmt = select(fact_table.c.id, *columns).where(
        *[fact_table.c[name] == value for name, value in record.items()],
        fact_table.c.author == author,
        fact_table.c.deleted_at.is_(None),
    )
    split = 1 + len(IDENTITY)
    live: dict[tuple[Any, ...], tuple[int, tuple[Any, ...]]] = {}
    for r in await conn.execute(stmt):
        live[tuple(r[1:split])] = (r[0], tuple(r[split:]))
    seen: set[tuple[Any, ...]] = set()
    bumped: set[int] = set()
    refreshed: dict[int, dict[str, Any]] = {}
    new: list[dict[str, Any]] = []
    for row in rows:
        identity = tuple(row[name] for name in IDENTITY)
        if identity in seen:
            continue
        seen.add(identity)
        support = tuple(row[name] for name in SUPPORT)
        if identity not in live:
            new.append({**record, **row, "author": author})
        elif support == live[identity][1]:
            bumped.add(live[identity][0])
        else:
            refreshed[live[identity][0]] = {name: row[name] for name in SUPPORT}
    if bumped:
        bump = (
            update(fact_table)
            .where(fact_table.c.id.in_(bumped))
            .values(updated_at=func.now())
        )
        await conn.execute(bump)
    for fact_id, replaced in refreshed.items():
        refresh = (
            update(fact_table)
            .where(fact_table.c.id == fact_id)
            .values(**replaced, updated_at=func.now())
        )
        await conn.execute(refresh)
    if new:
        await conn.execute(insert(fact_table), new)
    return bool(new or refreshed)


# A resource's picking function: from its live values by property and its columns as
# they stand, return the columns it derives. Pure, so a write and a retire share it.
Pick = Callable[[Mapping[str, Sequence[LangStr]], Mapping[str, Any]], dict[str, Any]]


async def save_with_facts(
    conn: AsyncConnection,
    table: Table,
    existing_id: int | None,
    columns: dict[str, Any],
    namespace: str,
    key: str,
    same_as: Sequence[RecordRef],
    facts: FactsWrite | None,
    op: Operation,
    pick: Pick | None = None,
) -> tuple[RowMapping, bool]:
    """Save a resource as `save_resource` does, then add the write's facts.

    The facts attach to the record the write addresses, and their author is the
    operation's account. With `pick`, the picked columns are computed first, from
    the facts the resource will hold after the write, the claims this write
    deprecates left out, and saved with the rest.
    """
    rows: list[dict[str, Any]] = []
    if facts is not None:
        rows = clean_facts(table.name, facts)
    if pick is not None:
        stored: Mapping[str, Any] = {}
        values: dict[str, list[LangStr]] = defaultdict(list)
        deprecated = {
            (w["property"], w["value"], w["lang"])
            for w in rows
            if w["rank"] == Rank.deprecated.value
        }
        if existing_id is not None:
            stored = dict(await get_resource(conn, table, existing_id))
            held = await fact_values(conn, table.name, existing_id)
            for prop, found in held.items():
                values[prop] = [v for v in found if (prop, v, v.lang) not in deprecated]
        for written in rows:
            if written["rank"] != Rank.deprecated.value:
                value = LangStr(written["value"], lang=written["lang"])
                values[written["property"]].append(value)
        columns = {**columns, **pick(values, {**stored, **columns})}
    row, created, changed = await save_resource(
        conn, table, existing_id, columns, namespace, key, same_as
    )
    if rows:
        record = {"resource": table.name, "namespace": namespace, "key": key}
        if await add_facts(conn, record, rows, op.account.id):
            await mark_changed(conn, table, [row["id"]])
            row = await get_resource(conn, table, row["id"])
            changed = True
    if changed:
        op.touch(table.name, row["id"])
    return row, created


async def retire_derived_facts(
    conn: AsyncConnection,
    table: Table,
    resource_id: int,
    keep: tuple[str, str] | None = None,
) -> bool:
    """Retire a resource's live derived facts, those on the `keep` record excepted.

    For a writer before it derives afresh, and after a merge, which brings the
    loser's derived facts along: `keep` names the survivor's own record. Returns
    whether any were retired.
    """
    records = select(record_table.c.namespace, record_table.c.key).where(
        record_table.c.resource == table.name,
        record_table.c.resource_id == resource_id,
    )
    stmt = (
        update(fact_table)
        .where(
            fact_table.c.resource == table.name,
            tuple_(fact_table.c.namespace, fact_table.c.key).in_(records),
            fact_table.c.rank == Rank.derived.value,
            fact_table.c.deleted_at.is_(None),
        )
        .values(deleted_at=func.now())
        .returning(fact_table.c.id)
    )
    if keep is not None:
        stmt = stmt.where(
            tuple_(fact_table.c.namespace, fact_table.c.key) != tuple_(*keep)
        )
    return (await conn.execute(stmt)).first() is not None


def record_join() -> ColumnElement[bool]:
    return and_(
        fact_table.c.resource == record_table.c.resource,
        fact_table.c.namespace == record_table.c.namespace,
        fact_table.c.key == record_table.c.key,
    )


async def fact_values(
    conn: AsyncConnection, resource: str, resource_id: int
) -> dict[str, list[LangStr]]:
    """Return the values picking works from: live facts that are not deprecated."""
    values: dict[str, list[LangStr]] = defaultdict(list)
    for prop, facts in (await facts_of(conn, resource, resource_id)).items():
        for fact in facts:
            if fact.rank != Rank.deprecated:
                values[prop].append(LangStr(fact.value, lang=fact.lang))
    return values


async def repick(
    conn: AsyncConnection, table: Table, ids: Sequence[int], pick: Pick
) -> None:
    """Recompute the picked columns of resources whose facts changed outside a write.

    A column that differs is updated and moves `changed_at`.
    """
    for resource_id in ids:
        stored = dict(await get_resource(conn, table, resource_id))
        picked = pick(await fact_values(conn, table.name, resource_id), stored)
        if differs(stored, picked):
            changed = {**picked, "changed_at": func.now()}
            await update_resource(conn, table, resource_id, changed)


async def facts_of(conn: AsyncConnection, resource: str, resource_id: int) -> FactsRead:
    """Return the live facts of a resource across all its records, by property."""
    stmt = (
        select(fact_table)
        .join(record_table, record_join())
        .where(
            record_table.c.resource == resource,
            record_table.c.resource_id == resource_id,
            fact_table.c.deleted_at.is_(None),
        )
        .order_by(fact_table.c.property, fact_table.c.id)
    )
    facts: FactsRead = defaultdict(list)
    for row in await conn.execute(stmt):
        fact = Fact(**row._mapping)
        facts[fact.property].append(FactRead.model_validate(fact.model_dump()))
    return dict(facts)


async def live_facts_of(
    conn: AsyncConnection, resource: str, ids: Sequence[int]
) -> dict[int, list[Fact]]:
    """Map each resource to its live facts across all its records, in one query."""
    if not ids:
        return {}
    stmt = (
        select(fact_table, record_table.c.resource_id)
        .join(record_table, record_join())
        .where(
            record_table.c.resource == resource,
            record_table.c.resource_id.in_(ids),
            fact_table.c.deleted_at.is_(None),
        )
        .order_by(fact_table.c.id)
    )
    facts: dict[int, list[Fact]] = defaultdict(list)
    for row in await conn.execute(stmt):
        values = dict(row._mapping)
        facts[values.pop("resource_id")].append(Fact(**values))
    return dict(facts)


async def purge_facts(conn: AsyncConnection, resource: str, resource_id: int) -> None:
    """Delete every fact row on a resource's records, retired ones included.

    For removal, where the data itself must go: retiring keeps the row and its value.
    """
    records = select(record_table.c.namespace, record_table.c.key).where(
        record_table.c.resource == resource,
        record_table.c.resource_id == resource_id,
    )
    await conn.execute(
        delete(fact_table).where(
            fact_table.c.resource == resource,
            tuple_(fact_table.c.namespace, fact_table.c.key).in_(records),
        )
    )


async def list_record_facts(
    conn: AsyncConnection,
    table: Table,
    namespace: str,
    key: str,
    include_deleted: bool = False,
) -> dict[str, list[RecordFactRead]]:
    """Return the facts of one record, by property, the retired ones on request."""
    await require_record(conn, table, namespace, key)
    stmt = (
        select(fact_table)
        .where(
            fact_table.c.resource == table.name,
            fact_table.c.namespace == namespace,
            fact_table.c.key == key,
        )
        .order_by(fact_table.c.property, fact_table.c.id)
    )
    if not include_deleted:
        stmt = stmt.where(fact_table.c.deleted_at.is_(None))
    facts: dict[str, list[RecordFactRead]] = defaultdict(list)
    for row in await conn.execute(stmt):
        fact = Fact(**row._mapping)
        facts[fact.property].append(RecordFactRead.model_validate(fact.model_dump()))
    return dict(facts)


async def require_record(
    conn: AsyncConnection, table: Table, namespace: str, key: str
) -> int:
    record = await get_record(conn, table.name, namespace, key)
    if record is None:
        msg = f"No {table.name} holds the record {namespace}/{key}"
        raise NotFound(msg, loc=("path",))
    return record.resource_id


async def retire_record_fact_rows(
    conn: AsyncConnection, table: Table, namespace: str, key: str
) -> int | None:
    """Retire the live facts of one record; returns its resource's id if any were.

    Leaves picked columns alone: `cadre.logic.retire` repicks them.
    """
    resource_id = await require_record(conn, table, namespace, key)
    stmt = (
        update(fact_table)
        .where(
            fact_table.c.resource == table.name,
            fact_table.c.namespace == namespace,
            fact_table.c.key == key,
            fact_table.c.deleted_at.is_(None),
        )
        .values(deleted_at=func.now())
        .returning(fact_table.c.id)
    )
    if (await conn.execute(stmt)).first() is None:
        return None
    await mark_changed(conn, table, [resource_id])
    return resource_id


async def retire_fact_rows(
    conn: AsyncConnection, authz: Authz, ids: Sequence[int], batch: bool = True
) -> dict[str, set[int]]:
    """Retire facts by id; returns the ids of the resources that lost a fact.

    An unknown id fails them all, a retired one is a no-op. Leaves picked columns
    alone: `cadre.logic.retire` repicks them.

    The caller needs `write` on the resource of every fact, so that one denial
    rejects the whole batch. `batch` places the error of an unknown id on the request
    body's `ids`.
    """
    found = select(fact_table.c.id, fact_table.c.resource).where(
        fact_table.c.id.in_(ids)
    )
    known = {row.id: row.resource for row in await conn.execute(found)}
    for i, fact_id in enumerate(ids):
        if fact_id not in known:
            loc = ("body", "ids", i) if batch else None
            raise NotFound(f"No fact with id {fact_id}", loc=loc)
    for resource in sorted(set(known.values())):
        authz.require(Resource(resource), Action.write)
    stmt = (
        update(fact_table)
        .where(fact_table.c.id.in_(ids), fact_table.c.deleted_at.is_(None))
        .values(deleted_at=func.now())
        .returning(fact_table.c.resource, fact_table.c.namespace, fact_table.c.key)
    )
    retired = {(r.resource, r.namespace, r.key) for r in await conn.execute(stmt)}
    if not retired:
        return {}
    record_key = tuple_(
        record_table.c.resource, record_table.c.namespace, record_table.c.key
    )
    owners = select(record_table.c.resource, record_table.c.resource_id).where(
        record_key.in_(retired)
    )
    changed: dict[str, set[int]] = defaultdict(set)
    for row in await conn.execute(owners):
        changed[row.resource].add(row.resource_id)
    for resource, resource_ids in changed.items():
        await mark_changed(conn, TABLES[resource], sorted(resource_ids))
    return dict(changed)
