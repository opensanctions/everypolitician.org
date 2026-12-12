from typing import Any

import pytest
from httpx2 import AsyncClient

GERMANY: dict[str, Any] = {"code": "de", "label": "Germany", "level": "national"}
CHANCELLOR: dict[str, Any] = {
    "label": "Chancellor",
    "territory": {"namespace": "rigour", "key": "de"},
}


@pytest.mark.asyncio
async def test_patch_creates_updates_and_deletes(client: AsyncClient) -> None:
    await client.patch("/api/1/territories/r/rigour/de", json=GERMANY)
    created = await client.patch(
        "/api/1/positions/r/wikidata/Q4970706", json=CHANCELLOR
    )
    assert created.status_code == 201, created.text
    position_id = created.json()["id"]
    updated = await client.patch(
        f"/api/1/positions/r/ep/{position_id}", json={"expected_size": 1}
    )
    assert updated.status_code == 200
    assert updated.json()["label"] == "Chancellor"
    assert updated.json()["expected_size"] == 1
    by_key = (await client.get("/api/1/positions/r/wikidata/Q4970706")).json()
    assert by_key == (await client.get(f"/api/1/positions/{position_id}")).json()

    page = await client.get("/api/1/positions", params={"aligned": "false"})
    assert page.json()["total"] == 1
    deleted = await client.delete(f"/api/1/positions/{position_id}")
    assert deleted.status_code == 204
    missing = await client.delete("/api/1/positions/r/wikidata/Q4970706")
    assert missing.status_code == 404


@pytest.mark.asyncio
async def test_successor_links_are_written_listed_and_deleted(
    client: AsyncClient,
) -> None:
    await client.patch("/api/1/territories/r/rigour/de", json=GERMANY)
    ids = []
    for key in ("Q1", "Q2"):
        created = await client.patch(
            f"/api/1/positions/r/wikidata/{key}", json=CHANCELLOR
        )
        ids.append(created.json()["id"])
    link = {"successor": {"namespace": "wikidata", "key": "Q2"}, "note": "renamed"}
    path = "/api/1/positions/r/wikidata/Q1/successors"
    created = await client.patch(path, json=link)
    assert created.status_code == 201, created.text
    updated = await client.patch(path, json={"successor": link["successor"]})
    assert updated.status_code == 200
    assert updated.json()["note"] == "renamed"

    for q1, q2 in [(ids[0], ids[1]), ("r/wikidata/Q1", "r/wikidata/Q2")]:
        successors = (await client.get(f"/api/1/positions/{q1}/successors")).json()
        predecessors = (await client.get(f"/api/1/positions/{q2}/predecessors")).json()
        assert successors == predecessors == [updated.json()]

    unlink = f"/api/1/positions/{ids[0]}/successors/{ids[1]}"
    assert (await client.delete(unlink)).status_code == 204
    assert (await client.delete(unlink)).status_code == 404
