from typing import Any

import pytest
from httpx2 import AsyncClient

GERMANY: dict[str, Any] = {"code": "de", "label": "Germany", "level": "national"}
CHANCELLOR: dict[str, Any] = {
    "label": "Chancellor",
    "territory": {"namespace": "rigour", "key": "de"},
}
SCHOLZ = {"namespace": "wikidata", "key": "Q61053"}
CHANCELLORSHIP = {"namespace": "wikidata", "key": "Q4970706"}


@pytest.mark.asyncio
async def test_patch_creates_updates_lists_and_deletes(client: AsyncClient) -> None:
    await client.patch("/api/1/territories/r/rigour/de", json=GERMANY)
    position = await client.patch(
        "/api/1/positions/r/wikidata/Q4970706", json=CHANCELLOR
    )
    person = await client.patch(
        "/api/1/persons/r/wikidata/Q61053", json={"label": "Olaf Scholz"}
    )
    created = await client.patch(
        "/api/1/tenures/r/test/1",
        json={
            "person": SCHOLZ,
            "position": CHANCELLORSHIP,
            "facts": {"startDate": [{"value": "2021-12"}]},
        },
    )
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["person"] == SCHOLZ and body["person_id"] == person.json()["id"]
    assert body["position_id"] == position.json()["id"]
    updated = await client.patch(
        f"/api/1/tenures/r/ep/{body['id']}", json={"status": "ended"}
    )
    assert updated.status_code == 200
    assert updated.json()["start_date"] == "2021-12"
    by_key = (await client.get("/api/1/tenures/r/test/1")).json()
    assert by_key == (await client.get(f"/api/1/tenures/{body['id']}")).json()

    params = {"person": [person.json()["id"], 999], "status": "ended"}
    page = (await client.get("/api/1/tenures", params=params)).json()
    assert page["results"] == [{k: v for k, v in by_key.items() if k != "facts"}]
    refused = await client.delete(f"/api/1/persons/{person.json()['id']}")
    assert refused.status_code == 400
    assert (await client.delete("/api/1/tenures/r/test/1")).status_code == 204
    assert (await client.delete(f"/api/1/tenures/{body['id']}")).status_code == 404
