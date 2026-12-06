from typing import Any

import pytest
from httpx2 import AsyncClient
from rigour.territories import get_territories, get_territory
from sqlalchemy.ext.asyncio import AsyncConnection

import jobs.territory_base as job
from cadre.logic.account import create_account
from cadre.model import Account, AccountKind

DE = "/api/1/territories/r/rigour/de"


async def changed_at(client: AsyncClient) -> dict[int, str]:
    page = (await client.get("/api/1/territories", params={"limit": 1000})).json()
    return {t["id"]: t["changed_at"] for t in page["results"]}


@pytest.fixture
def germany_only(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(job, "get_territories", lambda: [get_territory("de")])


def values(territory: dict[str, Any], prop: str) -> list[str]:
    return [f["value"] for f in territory["facts"].get(prop, [])]


@pytest.mark.asyncio
async def test_job_loads_rigour_territories_and_names_once(
    client: AsyncClient, account: Account, token: str
) -> None:
    expected = len(get_territories())
    assert await job.run(client, token) == (expected, 0, 0)
    page = (await client.get("/api/1/territories", params={"limit": 1})).json()
    assert page["total"] == expected

    de = (await client.get(DE)).json()
    bw = (await client.get("/api/1/territories/r/rigour/de-bw")).json()
    assert bw["parent_id"] == de["id"]
    assert bw["level"] == "regional"
    assert {"namespace": "wikidata", "key": "Q985"} in [
        {"namespace": r["namespace"], "key": r["key"]} for r in bw["records"]
    ]
    dd = (await client.get("/api/1/territories/r/rigour/dd")).json()
    assert dd["status"] == "historical"

    assert values(de, "name") == ["Germany"]
    assert "Federal Republic of Germany" in values(de, "alias")
    assert "Deutschland" in values(de, "alias")
    assert "Allemagne" in values(de, "weakAlias")
    facts = [f for found in de["facts"].values() for f in found]
    assert {(f["rank"], f["author"], f["lang"]) for f in facts} == {
        ("research", account.id, None)
    }

    before = await changed_at(client)
    assert await job.run(client, token) == (0, expected, 0)
    assert await changed_at(client) == before


@pytest.mark.asyncio
async def test_a_dropped_name_is_retired_on_the_next_run(
    client: AsyncClient,
    token: str,
    monkeypatch: pytest.MonkeyPatch,
    germany_only: None,
) -> None:
    await job.run(client, token)
    names = dict(job.rigour_names())
    strong, weak = names["de"]
    names["de"] = (strong, [w for w in weak if w != "Allemagne"])
    monkeypatch.setattr(job, "rigour_names", lambda: names)
    before = (await client.get(DE)).json()

    assert (await job.run(client, token))[2] == 1
    de = (await client.get(DE)).json()
    assert "Allemagne" not in values(de, "weakAlias")
    assert de["changed_at"] > before["changed_at"]
    listed = await client.get(f"{DE}/facts", params={"include_deleted": True})
    (retired,) = [f for f in listed.json()["weakAlias"] if f["deleted_at"]]
    assert retired["value"] == "Allemagne"


async def write_as_other(
    client: AsyncClient, conn: AsyncConnection, facts: dict[str, Any]
) -> None:
    _, secret = await create_account(conn, AccountKind.user, roles=["policy-editor"])
    await conn.commit()
    headers = {"Authorization": f"Bearer {secret}"}
    written = await client.patch(DE, json={"facts": facts}, headers=headers)
    assert written.status_code == 200, written.text


@pytest.mark.asyncio
async def test_names_from_other_accounts_are_retired(
    client: AsyncClient, conn: AsyncConnection, token: str, germany_only: None
) -> None:
    await job.run(client, token)
    await write_as_other(client, conn, {"alias": [{"value": "Teutonia"}]})

    assert (await job.run(client, token))[2] == 1
    assert "Teutonia" not in values((await client.get(DE)).json(), "alias")


@pytest.mark.asyncio
async def test_facts_of_other_properties_survive(
    client: AsyncClient, conn: AsyncConnection, token: str, germany_only: None
) -> None:
    await job.run(client, token)
    await write_as_other(client, conn, {"summary": [{"value": "A federal state."}]})

    assert (await job.run(client, token))[2] == 0
    assert values((await client.get(DE)).json(), "summary") == ["A federal state."]
