import pytest
from httpx2 import AsyncClient


@pytest.mark.asyncio
async def test_regime_and_rule_writes_by_code(
    client: AsyncClient, seeded: None
) -> None:
    regime = {"label": "AMLR", "issuer": {"namespace": "rigour", "key": "eu"}}
    created = await client.patch("/api/1/regimes/EU-AMLR", json=regime)
    assert created.status_code == 201, created.text
    assert isinstance(created.json()["issuer_id"], int)

    rule = {
        "regime_code": "EU-AMLR",
        "label": "Executive",
        "levels": ["national"],
        "scope": "domestic",
        "after_office_minimum": 365,
        "position_types": [{"type": "head_of_state", "note": "Monarchs too"}],
    }
    response = await client.patch("/api/1/rules/EU-AMLR-EXECUTIVE", json=rule)
    assert response.status_code == 201, response.text
    assert response.json()["position_types"] == [
        {"type": "head_of_state", "note": "Monarchs too"}
    ]
    response = await client.patch(
        "/api/1/rules/EU-AMLR-EXECUTIVE", json={**rule, "position_types": []}
    )
    assert response.status_code == 200
    fetched = (await client.get("/api/1/rules/EU-AMLR-EXECUTIVE")).json()
    assert fetched["position_types"] == []
    assert fetched["after_office_minimum"] == 365

    refused = await client.delete("/api/1/regimes/EU-AMLR")
    assert refused.status_code == 400
    assert (await client.delete("/api/1/rules/EU-AMLR-EXECUTIVE")).status_code == 204
    assert (await client.delete("/api/1/regimes/EU-AMLR")).status_code == 204


@pytest.mark.asyncio
async def test_rules_filter_on_repeated_regimes(
    client: AsyncClient, seeded: None
) -> None:
    page = (await client.get("/api/1/rules", params={"regime": ["B", "X"]})).json()
    assert page["total"] == 1
    assert page["results"][0]["code"] == "B-1"
    assert page["results"][0]["position_types"] == [
        {"type": "government.minister", "note": None}
    ]
