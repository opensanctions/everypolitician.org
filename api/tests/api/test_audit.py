from typing import Any

import pytest
import pytest_asyncio
from httpx2 import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncConnection

from cadre.logic.audit import read_events
from cadre.model import Account, audit_event_table
from cadre.shapes.audit import EventRead, TouchedResource
from tests.conftest import ClientFactory

PREFIXES = {
    "territory": "territories",
    "body": "bodies",
    "position": "positions",
    "person": "persons",
    "tenure": "tenures",
}
NOTE = "Seen on the official page"


def ref(key: str) -> dict[str, str]:
    return {"namespace": "test", "key": key}


EU = {"namespace": "rigour", "key": "eu"}


def named(label: str, **fields: Any) -> dict[str, Any]:
    return {"label": label, "facts": {"name": [{"value": label}]}, **fields}


WORLD: list[tuple[str, str, dict[str, Any]]] = [
    ("territory", "t1", named("T1", level="national", parent=EU)),
    ("territory", "t2", {"label": "T2", "level": "national", "parent": EU}),
    ("territory", "t3", {"label": "T3", "level": "national", "parent": EU}),
    ("body", "b1", named("B1", territory=ref("t1"))),
    ("body", "b2", {"label": "B2", "territory": ref("t1")}),
    ("body", "b3", {"label": "B3", "territory": ref("t1")}),
    ("position", "p1", named("P1", territory=ref("t1"))),
    ("position", "p2", {"label": "P2", "territory": ref("t1")}),
    ("position", "p3", {"label": "P3", "territory": ref("t1")}),
    ("person", "h1", named("H1")),
    ("person", "h2", {"label": "H2"}),
    ("person", "h3", {"label": "H3"}),
    (
        "tenure",
        "x1",
        {
            "person": ref("h1"),
            "position": ref("p1"),
            "same_as": [ref("x1b")],
            "facts": {"startDate": [{"value": "2020"}]},
        },
    ),
    ("tenure", "x2", {"person": ref("h2"), "position": ref("p2")}),
    ("tenure", "x3", {"person": ref("h2"), "position": ref("p2")}),
]

# A path parameter as a record key whose resource's id the call names, or as the
# resource whose record's first fact it names.
Id = tuple[str, str]
Fact = tuple[str, str, str]
# A touched resource by record key, or by code for a coded resource.
CODED = {"body_type", "position_type", "regime", "rule"}

RULE = {"regime_code": "A", "label": "A-3", "levels": ["national"], "scope": "domestic"}
COURT = ("PATCH", "/body-types/court", {"label": "Court"})
JUDGE = ("PATCH", "/position-types/court.judge", {"role": "head", "label": "Judge"})
REGIME = (
    "PATCH",
    "/regimes/C",
    {"label": "C", "issuer": EU},
)
RESTRICT = ("POST", "/persons/{h1}/_restrict", None)
SUCCESSOR = ("PATCH", "/positions/r/test/p1/successors", {"successor": ref("p2")})


def resource_rows(resource: str, keys: list[str]) -> list[Any]:
    """The rows every record-addressed resource shares: merge, write, deletes, retire."""
    prefix = PREFIXES[resource]
    first, second, third = keys
    path = f"/{prefix}/r/{{namespace}}/{{key}}"
    return [
        (
            "POST",
            f"/{prefix}/_merge",
            {},
            {"records": [ref(second), ref(third)]},
            [(resource, second), (resource, third)],
            [],
        ),
        ("PATCH", path, {"key": first}, {"label": "Changed"}, [(resource, first)], []),
        (
            "DELETE",
            f"/{prefix}/{{{resource}_id}}",
            {f"{resource}_id": (resource, third)},
            None,
            [(resource, third)],
            [],
        ),
        ("DELETE", path, {"key": third}, None, [(resource, third)], []),
        ("DELETE", f"{path}/facts", {"key": first}, None, [(resource, first)], []),
    ]


ROWS: list[Any] = [
    *resource_rows("territory", ["t1", "t2", "t3"]),
    *resource_rows("body", ["b1", "b2", "b3"]),
    *resource_rows("position", ["p1", "p2", "p3"]),
    *resource_rows("person", ["h1", "h2", "h3"]),
    (
        "POST",
        "/tenures/_merge",
        {},
        {"records": [ref("x2"), ref("x3")]},
        [("tenure", "x2"), ("tenure", "x3")],
        [],
    ),
    (
        "PATCH",
        "/tenures/r/{namespace}/{key}",
        {"key": "x1"},
        {"facts": {"endDate": [{"value": "2021"}]}},
        [("tenure", "x1")],
        [],
    ),
    (
        "DELETE",
        "/tenures/{tenure_id}",
        {"tenure_id": ("tenure", "x2")},
        None,
        [("tenure", "x2")],
        [],
    ),
    (
        "DELETE",
        "/tenures/r/{namespace}/{key}",
        {"key": "x2"},
        None,
        [("tenure", "x2")],
        [],
    ),
    (
        "DELETE",
        "/tenures/r/{namespace}/{key}/facts",
        {"key": "x1"},
        None,
        [("tenure", "x1")],
        [],
    ),
    (
        "PATCH",
        "/positions/r/{namespace}/{key}/successors",
        {"key": "p1"},
        {"successor": ref("p2")},
        [("position", "p1")],
        [],
    ),
    (
        "DELETE",
        "/positions/{position_id}/successors/{successor_id}",
        {"position_id": ("position", "p1"), "successor_id": ("position", "p2")},
        None,
        [("position", "p1")],
        [SUCCESSOR],
    ),
    (
        "PATCH",
        "/positions/r/{namespace}/{key}/pages",
        {"key": "p1"},
        {"url": "https://example.org/p1"},
        [("position", "p1")],
        [],
    ),
    *[
        (
            "POST",
            f"/persons/{{person_id}}/_{decision}",
            {"person_id": ("person", "h1")},
            None,
            [("person", "h1")],
            before,
        )
        for decision, before in [
            ("restrict", []),
            ("suppress", []),
            ("release", [RESTRICT]),
        ]
    ],
    (
        "DELETE",
        "/facts/{fact_id}",
        {"fact_id": ("fact", "person", "h1")},
        None,
        [("person", "h1")],
        [],
    ),
    (
        "POST",
        "/facts/_delete",
        {},
        "facts",
        [("territory", "t1"), ("person", "h1")],
        [],
    ),
    (
        "PATCH",
        "/body-types/{code}",
        {"code": "court"},
        COURT[2],
        [("body_type", "court")],
        [],
    ),
    (
        "DELETE",
        "/body-types/{code}",
        {"code": "court"},
        None,
        [("body_type", "court")],
        [COURT],
    ),
    (
        "PATCH",
        "/position-types/{code}",
        {"code": "court.judge"},
        JUDGE[2],
        [("position_type", "court.judge")],
        [],
    ),
    (
        "DELETE",
        "/position-types/{code}",
        {"code": "court.judge"},
        None,
        [("position_type", "court.judge")],
        [JUDGE],
    ),
    ("PATCH", "/regimes/{code}", {"code": "C"}, REGIME[2], [("regime", "C")], []),
    ("DELETE", "/regimes/{code}", {"code": "C"}, None, [("regime", "C")], [REGIME]),
    ("PATCH", "/rules/{code}", {"code": "A-3"}, RULE, [("rule", "A-3")], []),
    ("DELETE", "/rules/{code}", {"code": "A-1"}, None, [("rule", "A-1")], []),
    ("POST", "/accounts", {}, {"name": "job"}, [("account", "new")], []),
    (
        "PATCH",
        "/accounts/{account_id}",
        {"account_id": ("account", "self")},
        {"roles": ["admin", "data-viewer"]},
        [("account", "self")],
        [],
    ),
    (
        "POST",
        "/accounts/{account_id}/_rotate",
        {"account_id": ("account", "self")},
        None,
        [("account", "self")],
        [],
    ),
]


@pytest_asyncio.fixture
async def world(client: AsyncClient, seeded: None) -> None:
    for resource, key, body in WORLD:
        path = f"/api/1/{PREFIXES[resource]}/r/test/{key}"
        response = await client.patch(path, json=body)
        assert response.status_code == 201, response.text


async def resource_id(client: AsyncClient, resource: str, key: str) -> int:
    response = await client.get(f"/api/1/{PREFIXES[resource]}/r/test/{key}")
    return int(response.json()["id"])


async def fact_id(client: AsyncClient, resource: str, key: str) -> int:
    response = await client.get(f"/api/1/{PREFIXES[resource]}/r/test/{key}/facts")
    return int(next(iter(response.json().values()))[0]["id"])


async def latest_event(conn: AsyncConnection) -> EventRead:
    latest = await conn.scalar(select(func.max(audit_event_table.c.id)))
    assert latest is not None
    (event,) = await read_events(conn, [latest])
    return event


@pytest.mark.parametrize(
    ("method", "template", "params", "body", "touched", "before"),
    ROWS,
    ids=[f"{row[0]} {row[1]}" for row in ROWS],
)
@pytest.mark.asyncio
async def test_every_write_leaves_one_event_of_its_call(
    client: AsyncClient,
    conn: AsyncConnection,
    account: Account,
    world: None,
    method: str,
    template: str,
    params: dict[str, Any],
    body: Any,
    touched: list[tuple[str, str]],
    before: list[tuple[str, str, Any]],
) -> None:
    h1 = await resource_id(client, "person", "h1")
    for before_method, before_path, before_body in before:
        path = "/api/1" + before_path.format(h1=h1)
        response = await client.request(before_method, path, json=before_body)
        assert response.is_success, response.text
    values: dict[str, Any] = {"namespace": "test"}
    # The test's account is the only one, so the one a call creates comes next.
    accounts = {"self": account.id, "new": account.id + 1}
    for name, value in params.items():
        if isinstance(value, tuple) and value[0] == "account":
            values[name] = accounts[value[1]]
        elif isinstance(value, tuple) and value[0] == "fact":
            values[name] = await fact_id(client, value[1], value[2])
        elif isinstance(value, tuple):
            values[name] = await resource_id(client, *value)
        else:
            values[name] = value
    if body == "facts":
        ids = [
            await fact_id(client, r, k)
            for r, k in [("territory", "t1"), ("person", "h1")]
        ]
        body = {"ids": ids}
    refs = [
        TouchedResource(
            resource=resource,
            ref=key
            if resource in CODED
            else str(accounts[key])
            if resource == "account"
            else str(await resource_id(client, resource, key)),
        )
        for resource, key in touched
    ]
    query = {}
    if body is None:
        query = {"note": NOTE}
    else:
        body = {**body, "audit": {"note": NOTE}}

    response = await client.request(
        method, "/api/1" + template.format(**values), json=body, params=query
    )
    assert response.is_success, response.text

    event = await latest_event(conn)
    assert event.action == f"{method} {template}"
    assert event.account_id == account.id
    assert event.note == NOTE
    assert event.body == body
    assert event.resources == sorted(refs, key=lambda r: (r.resource, r.ref))


@pytest.mark.asyncio
async def test_every_write_route_has_an_audit_row(client: AsyncClient) -> None:
    spec = (await client.get("/openapi.json")).json()
    writes = {
        (method.upper(), path.removeprefix("/api/1"))
        for path, item in spec["paths"].items()
        for method in item
        if method != "get" and not path.endswith("/_reconcile")
    }
    assert writes == {(row[0], row[1]) for row in ROWS}


@pytest.mark.parametrize(
    ("method", "path", "body", "status", "before"),
    [
        pytest.param("DELETE", "/territories/r/test/t1", None, 400, [], id="refused"),
        pytest.param(
            "PATCH", "/persons/r/test/h2", {"label": "H2"}, 200, [], id="repeated"
        ),
        pytest.param(
            "POST",
            "/tenures/_merge",
            {"records": [ref("x1"), ref("x1b")]},
            200,
            [],
            id="merge of one resource",
        ),
        pytest.param(
            "DELETE", "/persons/r/test/h2/facts", None, 204, [], id="no live facts"
        ),
        pytest.param(
            "POST", "/persons/{h1}/_restrict", None, 200, [RESTRICT], id="restricted"
        ),
    ],
)
@pytest.mark.asyncio
async def test_a_write_that_changes_nothing_leaves_no_event(
    client: AsyncClient,
    conn: AsyncConnection,
    world: None,
    method: str,
    path: str,
    body: Any,
    status: int,
    before: list[tuple[str, str, Any]],
) -> None:
    h1 = await resource_id(client, "person", "h1")
    for before_method, before_path, before_body in before:
        path_before = "/api/1" + before_path.format(h1=h1)
        response = await client.request(before_method, path_before, json=before_body)
        assert response.is_success, response.text
    count = select(func.count()).select_from(audit_event_table)
    events = await conn.scalar(count)
    url = "/api/1" + path.format(h1=h1)
    response = await client.request(method, url, json=body)
    assert response.status_code == status, response.text
    assert await conn.scalar(count) == events


@pytest.mark.asyncio
async def test_history_lists_a_resources_events_and_a_tombstone_keeps_its_own(
    client: AsyncClient, world: None
) -> None:
    survivor = await resource_id(client, "person", "h2")
    loser = await resource_id(client, "person", "h3")
    body = {"records": [ref("h2"), ref("h3")], "audit": {"note": NOTE}}
    assert (await client.post("/api/1/persons/_merge", json=body)).is_success
    await client.patch("/api/1/persons/r/test/h2", json={"label": "H"})

    survivor_history = (await client.get(f"/api/1/persons/{survivor}/history")).json()
    loser_history = (await client.get(f"/api/1/persons/{loser}/history")).json()
    assert survivor_history["total"] == 3
    actions = [e["action"] for e in survivor_history["results"]]
    assert actions == [
        "PATCH /persons/r/{namespace}/{key}",
        "POST /persons/_merge",
        "PATCH /persons/r/{namespace}/{key}",
    ]
    merge = survivor_history["results"][1]
    assert loser_history["results"] == [merge, *loser_history["results"][1:]]
    assert loser_history["total"] == 2
    assert {(m["key"], m["from_id"], m["to_id"]) for m in merge["moved"]} == {
        ("h3", loser, survivor),
        (str(loser), loser, survivor),
    }
    rule = (await client.get("/api/1/rules/A-1/history")).json()
    assert rule["total"] == 0


@pytest.mark.parametrize(
    ("roles", "status"),
    [(None, 401), (["data-viewer"], 403), (["data-editor"], 403), (["admin"], 200)],
)
@pytest.mark.asyncio
async def test_history_is_read_by_admin_only(
    client_as: ClientFactory, roles: list[str] | None, status: int
) -> None:
    if roles is None:
        caller = await client_as(anonymous=True)
    else:
        caller = await client_as(*roles)
    response = await caller.get("/api/1/persons/1/history")
    assert response.status_code == status
