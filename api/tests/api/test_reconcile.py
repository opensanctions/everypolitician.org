import pytest
import pytest_asyncio
from httpx2 import AsyncClient

from tests.conftest import ClientFactory


def record(namespace: str, key: str) -> dict[str, str]:
    return {"namespace": namespace, "key": key}


@pytest_asyncio.fixture
async def world(client: AsyncClient) -> None:
    """Germany with a chancellor and two people named Scholz, one in office."""
    germany = {"code": "de", "label": "Germany", "level": "national"}
    await client.patch("/api/1/territories/r/rigour/de", json=germany)
    head = {"role": "head", "label": "Head of government"}
    await client.patch("/api/1/position-types/government.head", json=head)
    chancellor = {"label": "Chancellor", "territory": record("rigour", "de")}
    await client.patch("/api/1/positions/r/wikidata/Q1", json=chancellor)
    for key in ("Q10", "Q15"):
        scholz = {"facts": {"name": [{"value": "Olaf Scholz"}]}}
        await client.patch(f"/api/1/persons/r/wikidata/{key}", json=scholz)
    term = {"person": record("wikidata", "Q10"), "position": record("wikidata", "Q1")}
    await client.patch("/api/1/tenures/r/test/T1", json=term)


@pytest.mark.asyncio
async def test_reconcile_answers_a_page_of_hits_with_scores(
    client: AsyncClient, world: None
) -> None:
    position = (await client.get("/api/1/positions/r/wikidata/Q1")).json()["id"]
    query = {"names": ["Olaf Scholz"], "adjacent": [f"position:{position}"], "limit": 5}
    response = await client.post("/api/1/persons/_reconcile", json=query)
    assert response.status_code == 200, response.text
    page = response.json()
    assert page["total"] == 2 and page["limit"] == 5 and page["offset"] == 0
    keys = [
        [r["key"] for r in hit["records"] if r["namespace"] == "wikidata"]
        for hit in page["results"]
    ]
    assert keys == [["Q10"], ["Q15"]]
    scores = [hit["score"] for hit in page["results"]]
    assert scores == sorted(scores, reverse=True) and scores[0] > scores[1]


@pytest.mark.parametrize(
    ("path", "names"),
    [
        ("/api/1/territories/_reconcile", ["Germany"]),
        ("/api/1/bodies/_reconcile", ["Bundestag"]),
        ("/api/1/positions/_reconcile", ["Chancellor"]),
        ("/api/1/persons/_reconcile", ["Scholz"]),
        ("/api/1/body-types/_reconcile", ["Legislature"]),
        ("/api/1/position-types/_reconcile", ["government"]),
    ],
)
@pytest.mark.asyncio
async def test_every_resource_has_a_reconcile_route(
    client: AsyncClient, world: None, path: str, names: list[str]
) -> None:
    response = await client.post(path, json={"names": names})
    assert response.status_code == 200, response.text
    assert set(response.json()) == {"results", "total", "limit", "offset"}


@pytest.mark.asyncio
async def test_like_is_a_record_or_a_code(client: AsyncClient, world: None) -> None:
    query: dict[str, object] = {"like": record("wikidata", "Q10")}
    page = (await client.post("/api/1/persons/_reconcile", json=query)).json()
    assert [r["key"] for hit in page["results"] for r in hit["records"]][1] == "Q15"
    query = {"like": record("wikidata", "Q99")}
    response = await client.post("/api/1/persons/_reconcile", json=query)
    assert response.status_code == 404
    assert response.json()["errors"][0]["loc"] == ["body", "like"]
    query = {"like": "government.head"}
    response = await client.post("/api/1/position-types/_reconcile", json=query)
    assert response.status_code == 200 and response.json()["total"] == 0
    response = await client.post("/api/1/position-types/_reconcile", json={"like": "x"})
    assert response.status_code == 404
    assert response.json()["errors"][0]["loc"] == ["body", "like"]


@pytest.mark.parametrize(
    ("query", "loc"),
    [
        ({}, ["body", "names"]),
        ({"names": ["Scholz"], "limit": 0}, ["body", "limit"]),
        ({"names": ["Scholz"], "adjacent": ["nope:1"]}, ["body", "adjacent", 0]),
        ({"names": ["Scholz"], "match": "some"}, ["body", "match"]),
    ],
    ids=["nothing to search", "limit", "adjacent", "match"],
)
@pytest.mark.asyncio
async def test_the_body_is_validated(
    client: AsyncClient, world: None, query: dict[str, object], loc: list[object]
) -> None:
    response = await client.post("/api/1/persons/_reconcile", json=query)
    assert response.status_code == 400, response.text
    assert response.json()["errors"][0]["loc"] == loc


@pytest.mark.asyncio
async def test_reconcile_is_a_read(client_as: ClientFactory, world: None) -> None:
    query = {"names": ["Scholz"]}
    viewer = await client_as("data-viewer")
    response = await viewer.post("/api/1/persons/_reconcile", json=query)
    assert response.status_code == 200
    assert response.json()["total"] == 2
