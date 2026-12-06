from typing import Any

import pytest
from httpx2 import AsyncClient

GERMANY: dict[str, Any] = {"code": "de", "label": "Germany", "level": "national"}
BUNDESTAG: dict[str, Any] = {
    "label": "Bundestag",
    "territory": {"namespace": "rigour", "key": "de"},
}


@pytest.mark.asyncio
async def test_write_by_key_creates_updates_and_deletes(client: AsyncClient) -> None:
    await client.patch("/api/1/territories/r/rigour/de", json=GERMANY)
    created = await client.patch("/api/1/bodies/r/wikidata/Q154797", json=BUNDESTAG)
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["body_type_code"] is None
    assert {(r["namespace"], r["key"]) for r in body["records"]} == {
        ("wikidata", "Q154797"),
        ("ep", str(body["id"])),
    }
    updated = await client.patch(
        f"/api/1/bodies/r/ep/{body['id']}",
        json={**BUNDESTAG, "expected_size": 630},
    )
    assert updated.status_code == 200
    assert updated.json()["expected_size"] == 630
    by_id = (await client.get(f"/api/1/bodies/{body['id']}")).json()
    by_key = (await client.get("/api/1/bodies/r/wikidata/Q154797")).json()
    assert by_id == by_key == updated.json()

    deleted = await client.delete("/api/1/bodies/r/wikidata/Q154797")
    assert deleted.status_code == 204
    assert (await client.get(f"/api/1/bodies/{body['id']}")).status_code == 404
    assert (await client.delete(f"/api/1/bodies/{body['id']}")).status_code == 404


@pytest.mark.asyncio
async def test_list_filters_on_repeated_query_values(client: AsyncClient) -> None:
    await client.patch("/api/1/territories/r/rigour/de", json=GERMANY)
    parent = await client.patch("/api/1/bodies/r/wikidata/Q1", json=BUNDESTAG)
    parent_id = parent.json()["id"]
    committee = {
        **BUNDESTAG,
        "label": "Committee",
        "parent": {"namespace": "wikidata", "key": "Q1"},
    }
    child = await client.patch("/api/1/bodies/r/wikidata/Q2", json=committee)
    territory_id = parent.json()["territory_id"]

    page = (
        await client.get("/api/1/bodies", params={"territory": [territory_id, 999]})
    ).json()
    assert page["total"] == 2
    page = (await client.get("/api/1/bodies", params={"parent": parent_id})).json()
    assert [b["id"] for b in page["results"]] == [child.json()["id"]]
