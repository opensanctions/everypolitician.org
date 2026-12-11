import pytest
from httpx2 import AsyncClient

GERMANY = {"code": "de", "label": "Germany", "level": "national"}
CHANCELLOR = {
    "label": "Chancellor",
    "territory": {"namespace": "rigour", "key": "de"},
    "position_type_code": "government.head",
}
SCHOLZ = {"namespace": "wikidata", "key": "Q61053"}
CHANCELLORSHIP = {"namespace": "wikidata", "key": "Q4970706"}


@pytest.mark.asyncio
async def test_exposure_is_read_per_position_tenure_and_person(
    client: AsyncClient, seeded: None
) -> None:
    await client.patch("/api/1/territories/r/rigour/de", json=GERMANY)
    position = (
        await client.patch("/api/1/positions/r/wikidata/Q4970706", json=CHANCELLOR)
    ).json()
    person = (
        await client.patch(
            "/api/1/persons/r/wikidata/Q61053", json={"label": "Olaf Scholz"}
        )
    ).json()
    tenure = (
        await client.patch(
            "/api/1/tenures/r/test/1",
            json={
                "person": SCHOLZ,
                "position": CHANCELLORSHIP,
                "facts": {"endDate": [{"value": "2025-05-06"}]},
            },
        )
    ).json()

    response = await client.get(f"/api/1/positions/{position['id']}/exposure")
    assert response.status_code == 200, response.text
    assert response.json()["rules"] == ["A-1", "A-2"]
    assert response.json()["regimes"] == ["A"]
    assert response.json()["topics"] == ["gov.national"]

    params = {"as_of": "2026-01-01"}
    response = await client.get(
        f"/api/1/tenures/{tenure['id']}/exposure", params=params
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["as_of"] == "2026-01-01" and body["ended_on"] == "2025-05-06"
    assert [w["state"] for w in body["windows"]] == ["exposed", "exposed"]
    assert body["retention"] is None

    response = await client.get(
        f"/api/1/persons/{person['id']}/exposure", params={**params, "regime": "A"}
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["regimes"] == [{"regime": "A", "state": "exposed", "until": None}]
    assert body["retained"] is False and body["discarded"] is None
    assert [t["tenure"] for t in body["tenures"]] == [tenure["id"]]
    narrowed = await client.get(
        f"/api/1/persons/{person['id']}/exposure", params={"regime": "B"}
    )
    assert narrowed.json()["regimes"] == []
