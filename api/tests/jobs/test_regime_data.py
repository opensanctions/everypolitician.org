from pathlib import Path
from typing import Any

import pytest
import yaml
from httpx2 import AsyncClient

from jobs.regime_data import DATA_PATH, read_data, run


async def seed_issuers(client: AsyncClient, path: Path) -> None:
    for regime in read_data(path)["regimes"].values():
        key = regime["issuer"]["key"]
        data = {"code": key, "label": key, "level": "national"}
        response = await client.patch(f"/api/1/territories/r/rigour/{key}", json=data)
        assert response.status_code in (200, 201), response.text


def write_data(
    path: Path, rules: list[dict[str, Any]], types: list[str], topics: bool = True
) -> None:
    positions = [
        {"code": t, "body_type_code": "court", "role": "member", "label": t}
        for t in types
    ]
    court: dict[str, Any] = {"code": "court", "label": "Court"}
    if topics:
        court["topics"] = ["gov.judicial"]
    bodies = [court]
    with open(path / "types.yml", "w") as fh:
        yaml.safe_dump({"positions": positions, "bodies": bodies}, fh)
    (path / "regimes").mkdir(exist_ok=True)
    regime = {"code": "XX", "label": "Test regime", "issuer": "eu"}
    with open(path / "regimes" / "xx.yml", "w") as fh:
        yaml.safe_dump({"regime": regime, "rules": rules, "issues": ["x"]}, fh)


def judges_rule(code: str, *types: str) -> dict[str, Any]:
    return {
        "code": code,
        "label": code,
        "levels": ["national"],
        "scope": "domestic",
        "position_types": [{"type": t} for t in types],
    }


@pytest.mark.asyncio
async def test_job_loads_the_files_once(client: AsyncClient, token: str) -> None:
    await seed_issuers(client, DATA_PATH)
    total = sum(len(items) for items in read_data(DATA_PATH).values())
    assert await run(client, token) == {"created": total}

    rule = (await client.get("/api/1/rules/EU-AMLR-EXECUTIVE")).json()
    assert rule["regime_code"] == "EU-AMLR"
    assert rule["after_office_minimum"] == 365
    assert {link["type"] for link in rule["position_types"]} == {
        "head_of_state",
        "government.head",
        "government.minister",
        "government.deputy_minister",
    }
    regime = (await client.get("/api/1/regimes/EU-AMLR")).json()
    eu = (await client.get("/api/1/territories/r/rigour/eu")).json()
    assert regime["issuer_id"] == eu["id"]
    body_type = (await client.get("/api/1/body-types/central_bank")).json()
    assert "Bundesbank" in body_type["examples"]

    assert await run(client, token) == {"updated": total}


@pytest.mark.asyncio
async def test_job_clears_and_prunes_what_the_files_lack(
    client: AsyncClient, token: str, tmp_path: Path
) -> None:
    write_data(
        tmp_path,
        [judges_rule("XX-APEX", "court.apex"), judges_rule("XX-ALL", "court.judge")],
        ["court.apex", "court.judge"],
    )
    await seed_issuers(client, tmp_path)
    assert await run(client, token, tmp_path) == {"created": 6}

    rules = [judges_rule("XX-ALL", "court.judge")]
    write_data(tmp_path, rules, ["court.judge"], topics=False)
    assert await run(client, token, tmp_path) == {"updated": 4, "deleted": 2}
    assert (await client.get("/api/1/rules/XX-APEX")).status_code == 404
    assert (await client.get("/api/1/position-types/court.apex")).status_code == 404
    court = (await client.get("/api/1/body-types/court")).json()
    assert court["topics"] == []
