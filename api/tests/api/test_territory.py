from typing import Any

import pytest
from httpx2 import AsyncClient

GERMANY: dict[str, Any] = {"code": "de", "label": "Germany", "level": "national"}


@pytest.mark.asyncio
async def test_write_by_key_creates_then_updates(client: AsyncClient) -> None:
    created = await client.put("/api/v1/territories/r/rigour/de", json=GERMANY)
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["code"] == "de"
    assert body["parent_id"] is None
    assert {(r["namespace"], r["key"]) for r in body["records"]} == {
        ("rigour", "de"),
        ("ep", str(body["id"])),
    }
    updated = await client.put(
        "/api/v1/territories/r/rigour/de", json={**GERMANY, "label": "Deutschland"}
    )
    assert updated.status_code == 200
    assert updated.json()["id"] == body["id"]
    assert updated.json()["label"] == "Deutschland"


@pytest.mark.asyncio
async def test_get_by_id_and_by_key(client: AsyncClient) -> None:
    created = await client.put(
        "/api/v1/territories/r/rigour/de",
        json={**GERMANY, "same_as": [{"namespace": "wikidata", "key": "Q183"}]},
    )
    territory_id = created.json()["id"]
    by_id = await client.get(f"/api/v1/territories/{territory_id}")
    by_key = await client.get("/api/v1/territories/r/wikidata/Q183")
    assert by_id.status_code == by_key.status_code == 200
    assert by_id.json() == by_key.json() == created.json()


@pytest.mark.asyncio
async def test_list_pages(client: AsyncClient) -> None:
    for code in ["de", "fr", "it"]:
        await client.put(
            f"/api/v1/territories/r/rigour/{code}", json={**GERMANY, "code": code}
        )
    page = await client.get("/api/v1/territories", params={"limit": 2, "offset": 1})
    assert page.status_code == 200
    body = page.json()
    assert body["total"] == 3 and body["limit"] == 2 and body["offset"] == 1
    assert [t["code"] for t in body["results"]] == ["fr", "it"]
    assert (
        await client.get("/api/v1/territories", params={"limit": 0})
    ).status_code == 400


@pytest.mark.asyncio
async def test_openapi_lists_the_routes(client: AsyncClient) -> None:
    spec = (await client.get("/openapi.json")).json()
    assert set(spec["paths"]) == {
        "/api/v1/territories",
        "/api/v1/territories/{territory_id}",
        "/api/v1/territories/r/{namespace}/{key}",
    }
    assert "ErrorResponse" in spec["components"]["schemas"]
