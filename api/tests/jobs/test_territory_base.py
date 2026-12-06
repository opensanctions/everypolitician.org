import pytest
from httpx2 import AsyncClient
from rigour.territories import get_territories

from jobs.territory_base import run


@pytest.mark.asyncio
async def test_job_loads_rigour_territories_once(client: AsyncClient) -> None:
    expected = len(get_territories())
    assert await run(client) == (expected, 0)
    page = (await client.get("/api/v1/territories", params={"limit": 1})).json()
    assert page["total"] == expected

    de = (await client.get("/api/v1/territories/r/rigour/de")).json()
    bw = (await client.get("/api/v1/territories/r/rigour/de-bw")).json()
    assert bw["parent_id"] == de["id"]
    assert bw["level"] == "regional" and bw["is_fixed"] is True
    assert {"namespace": "wikidata", "key": "Q985"} in [
        {"namespace": r["namespace"], "key": r["key"]} for r in bw["records"]
    ]
    dd = (await client.get("/api/v1/territories/r/rigour/dd")).json()
    assert dd["status"] == "historical"

    assert await run(client) == (0, expected)
    assert (await client.get("/api/v1/territories", params={"limit": 1})).json()[
        "total"
    ] == expected
