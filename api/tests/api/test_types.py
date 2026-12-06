from typing import Any

import pytest
from httpx2 import AsyncClient

COURT: dict[str, Any] = {"label": "Court", "topics": ["gov.judicial"]}


@pytest.mark.asyncio
async def test_patch_creates_then_changes_and_delete_removes(
    client: AsyncClient,
) -> None:
    created = await client.patch("/api/1/body-types/court", json=COURT)
    assert created.status_code == 201, created.text
    assert created.json()["topics"] == ["gov.judicial"]
    judge = {"label": "Judge", "role": "member", "body_type_code": "court"}
    response = await client.patch("/api/1/position-types/court.judge", json=judge)
    assert response.status_code == 201, response.text
    assert response.json()["body_type_code"] == "court"

    updated = await client.patch("/api/1/body-types/court", json={"label": "Courts"})
    assert updated.status_code == 200
    assert updated.json()["topics"] == ["gov.judicial"]
    cleared = await client.patch("/api/1/body-types/court", json={"topics": None})
    assert cleared.json()["topics"] == []
    assert cleared.json()["label"] == "Courts"
    fetched = await client.get("/api/1/body-types/court")
    assert fetched.json() == cleared.json()

    refused = await client.delete("/api/1/body-types/court")
    assert refused.status_code == 400
    assert (await client.delete("/api/1/position-types/court.judge")).status_code == 204
    assert (await client.delete("/api/1/body-types/court")).status_code == 204
    assert (await client.get("/api/1/body-types/court")).status_code == 404
    page = (await client.get("/api/1/body-types")).json()
    assert page == {"results": [], "total": 0, "limit": 100, "offset": 0}


@pytest.mark.asyncio
async def test_position_types_filter_on_repeated_query_values(
    client: AsyncClient, seeded: None
) -> None:
    by_rule = await client.get("/api/1/position-types", params={"rule": ["A-1", "B-1"]})
    assert [t["code"] for t in by_rule.json()["results"]] == [
        "government.head",
        "government.minister",
        "head_of_state",
    ]
    by_both = await client.get(
        "/api/1/position-types", params={"rule": "A-2", "regime": "B"}
    )
    assert [t["code"] for t in by_both.json()["results"]] == ["government.minister"]
