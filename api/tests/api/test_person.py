import pytest
from httpx2 import AsyncClient


@pytest.mark.asyncio
async def test_patch_creates_updates_and_deletes(client: AsyncClient) -> None:
    created = await client.patch(
        "/api/1/persons/r/wikidata/Q61053", json={"label": "Olaf Scholz"}
    )
    assert created.status_code == 201, created.text
    person_id = created.json()["id"]
    updated = await client.patch(
        f"/api/1/persons/r/ep/{person_id}", json={"label": "Scholz"}
    )
    assert updated.status_code == 200
    by_key = (await client.get("/api/1/persons/r/wikidata/Q61053")).json()
    by_id = (await client.get(f"/api/1/persons/{person_id}")).json()
    assert by_key == by_id == updated.json()
    page = (await client.get("/api/1/persons")).json()
    listed = {k: v for k, v in by_id.items() if k != "facts"}
    assert page["total"] == 1 and page["results"] == [listed]

    deleted = await client.delete("/api/1/persons/r/wikidata/Q61053")
    assert deleted.status_code == 204
    assert (await client.delete(f"/api/1/persons/{person_id}")).status_code == 404
