from typing import Any

import pytest
from httpx2 import AsyncClient

from cadre.model import Account

GERMANY: dict[str, Any] = {"code": "de", "label": "Germany", "level": "national"}
NAMES: dict[str, Any] = {"name": [{"value": "Germany", "rank": "research"}]}
PATH = "/api/1/territories/r/rigour/de"


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


@pytest.mark.parametrize(
    ("method", "path", "json"),
    [
        ("PATCH", PATH, {**GERMANY, "facts": NAMES}),
        ("DELETE", f"{PATH}/facts", None),
        ("DELETE", "/api/1/facts/1", None),
        ("POST", "/api/1/facts/_delete", {"ids": [1]}),
    ],
)
@pytest.mark.asyncio
async def test_fact_writes_and_retirements_need_a_token(
    client: AsyncClient, method: str, path: str, json: Any
) -> None:
    response = await client.request(method, path, json=json)
    assert response.status_code == 401, response.text


@pytest.mark.asyncio
async def test_single_reads_and_writes_embed_facts_and_lists_do_not(
    client: AsyncClient, account: Account, token: str
) -> None:
    written = await client.patch(
        PATH, json={**GERMANY, "facts": NAMES}, headers=bearer(token)
    )
    assert written.status_code == 201, written.text
    (fact,) = written.json()["facts"]["name"]
    assert fact["value"] == "Germany" and fact["rank"] == "research"
    assert fact["author"] == account.id
    assert (fact["namespace"], fact["key"]) == ("rigour", "de")

    by_id = await client.get(f"/api/1/territories/{written.json()['id']}")
    by_key = await client.get(PATH)
    assert by_id.json() == by_key.json() == written.json()
    listed = (await client.get("/api/1/territories")).json()["results"]
    assert "facts" not in listed[0]

    unknown = await client.patch(
        PATH, json={"facts": {"birthDate": [{"value": "2000"}]}}, headers=bearer(token)
    )
    assert unknown.status_code == 400
    assert unknown.json()["errors"][0]["loc"] == ["body", "facts", "birthDate"]


@pytest.mark.asyncio
async def test_retiring_answers_no_content_and_lists_show_retired_facts(
    client: AsyncClient, token: str
) -> None:
    facts = {"alias": [{"value": "BRD"}, {"value": "Bund"}, {"value": "DE"}]}
    written = await client.patch(
        PATH, json={**GERMANY, "facts": facts}, headers=bearer(token)
    )
    brd, bund, _ = [f["id"] for f in written.json()["facts"]["alias"]]
    auth = bearer(token)

    for _ in range(2):
        retired = await client.delete(f"/api/1/facts/{brd}", headers=auth)
        assert retired.status_code == 204
    assert (await client.delete("/api/1/facts/999", headers=auth)).status_code == 404
    batch = await client.post(
        "/api/1/facts/_delete", json={"ids": [bund, 999]}, headers=auth
    )
    assert batch.status_code == 404
    assert batch.json()["errors"][0]["loc"] == ["body", "ids", 1]
    batch = await client.post(
        "/api/1/facts/_delete", json={"ids": [bund]}, headers=auth
    )
    assert batch.status_code == 204
    assert (await client.delete(f"{PATH}/facts", headers=auth)).status_code == 204

    assert (await client.get(f"{PATH}/facts")).json() == {}
    listed = await client.get(f"{PATH}/facts", params={"include_deleted": True})
    aliases = listed.json()["alias"]
    assert len(aliases) == 3 and all(f["deleted_at"] for f in aliases)
    assert (await client.get(PATH)).json()["facts"] == {}
