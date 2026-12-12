from typing import Any

import pytest
from httpx2 import AsyncClient

GERMANY: dict[str, Any] = {"code": "de", "label": "Germany", "level": "national"}
CHANCELLOR: dict[str, Any] = {
    "label": "Chancellor",
    "territory": {"namespace": "rigour", "key": "de"},
}


@pytest.mark.asyncio
async def test_pages_are_written_and_queued(client: AsyncClient) -> None:
    await client.patch("/api/1/territories/r/rigour/de", json=GERMANY)
    position = await client.patch("/api/1/positions/r/wikidata/Q1", json=CHANCELLOR)
    path = "/api/1/positions/r/wikidata/Q1/pages"
    created = await client.patch(path, json={"url": "https://a.example"})
    assert created.status_code == 201, created.text
    assert created.json()["status"] == "candidate"
    await client.patch(path, json={"url": "https://b.example", "status": "broken"})
    updated = await client.patch(
        path, json={"url": "https://a.example", "read_at": "2026-12-06T10:00:00Z"}
    )
    assert updated.status_code == 200
    assert updated.json()["status"] == "candidate"

    for address in (position.json()["id"], "r/wikidata/Q1"):
        listed = await client.get(f"/api/1/positions/{address}/pages")
        assert [p["url"] for p in listed.json()] == [
            "https://a.example",
            "https://b.example",
        ]
    queue = await client.get(
        "/api/1/position-pages", params={"status": ["candidate", "rejected"]}
    )
    assert queue.json()["total"] == 1
    assert queue.json()["results"] == [updated.json()]
