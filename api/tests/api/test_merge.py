from typing import Any

import pytest
from httpx2 import AsyncClient

from tests.api.test_errors import assert_error_shape
from tests.conftest import ClientFactory

PERSONS = "/api/1/persons"
TERRITORIES = "/api/1/territories"
GERMANY: dict[str, Any] = {"code": "de", "label": "Germany", "level": "national"}


def record(namespace: str, key: str) -> dict[str, str]:
    return {"namespace": namespace, "key": key}


async def two_persons(client: AsyncClient) -> tuple[int, int]:
    first = await client.patch(f"{PERSONS}/r/wikidata/Q1", json={"label": "A"})
    second = await client.patch(f"{PERSONS}/r/wikidata/Q2", json={"label": "B"})
    return first.json()["id"], second.json()["id"]


@pytest.mark.asyncio
async def test_merge_folds_into_the_lowest_id_and_tombstones_the_rest(
    client: AsyncClient,
) -> None:
    survivor, loser = await two_persons(client)
    merged = await client.post(
        f"{PERSONS}/_merge",
        json={"records": [record("wikidata", "Q2"), record("wikidata", "Q1")]},
    )
    assert merged.status_code == 200, merged.text
    body = merged.json()
    assert body["id"] == survivor and body["label"] == "A"
    assert {(r["namespace"], r["key"]) for r in body["records"]} == {
        ("ep", str(survivor)),
        ("ep", str(loser)),
        ("wikidata", "Q1"),
        ("wikidata", "Q2"),
    }
    by_key = await client.get(f"{PERSONS}/r/wikidata/Q2")
    assert by_key.json() == body
    gone = await client.get(f"{PERSONS}/{loser}")
    assert gone.status_code == 301
    assert gone.headers["location"] == f"{PERSONS}/{survivor}"
    assert_error_shape(await client.delete(f"{PERSONS}/{loser}"), 409, None)
    listed = await client.get(PERSONS)
    assert [p["id"] for p in listed.json()["results"]] == [survivor]


@pytest.mark.asyncio
async def test_merge_refuses_what_it_cannot_resolve_or_may_not_do(
    client: AsyncClient, client_as: ClientFactory
) -> None:
    await two_persons(client)
    unknown = await client.post(
        f"{PERSONS}/_merge",
        json={"records": [record("wikidata", "Q1"), record("wikidata", "Q9")]},
    )
    assert_error_shape(unknown, 404, ["body", "records", 1])
    alone = await client.post(
        f"{PERSONS}/_merge", json={"records": [record("wikidata", "Q1")]}
    )
    assert_error_shape(alone, 400, ["body", "records"])
    for code in ("de", "fr"):
        await client.patch(
            f"{TERRITORIES}/r/rigour/{code}", json={**GERMANY, "code": code}
        )
    refused = await client.post(
        f"{TERRITORIES}/_merge",
        json={"records": [record("rigour", "de"), record("rigour", "fr")]},
    )
    assert_error_shape(refused, 409, None)
    assert "rigour" in refused.json()["detail"]
    viewer = await client_as("data-viewer")
    forbidden = await viewer.post(
        f"{PERSONS}/_merge",
        json={"records": [record("wikidata", "Q1"), record("wikidata", "Q2")]},
    )
    assert_error_shape(forbidden, 403, None)


@pytest.mark.asyncio
async def test_same_as_merges_the_resources_it_names(client: AsyncClient) -> None:
    survivor, loser = await two_persons(client)
    written = await client.patch(
        f"{PERSONS}/r/wikidata/Q2",
        json={"label": "A. B.", "same_as": [record("wikidata", "Q1")]},
    )
    assert written.status_code == 200, written.text
    body = written.json()
    assert body["id"] == survivor and body["label"] == "A. B."
    assert ("wikidata", "Q2") in {(r["namespace"], r["key"]) for r in body["records"]}
    assert (await client.get(f"{PERSONS}/{loser}")).status_code == 301
