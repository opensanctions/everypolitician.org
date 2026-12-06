import pytest
from httpx2 import AsyncClient


@pytest.mark.asyncio
async def test_openapi_lists_the_routes(client: AsyncClient) -> None:
    spec = (await client.get("/openapi.json")).json()
    assert set(spec["paths"]) == {
        "/api/1/territories",
        "/api/1/territories/_merge",
        "/api/1/territories/{territory_id}",
        "/api/1/territories/r/{namespace}/{key}",
        "/api/1/territories/r/{namespace}/{key}/facts",
        "/api/1/bodies",
        "/api/1/bodies/_merge",
        "/api/1/bodies/{body_id}",
        "/api/1/bodies/r/{namespace}/{key}",
        "/api/1/bodies/r/{namespace}/{key}/facts",
        "/api/1/positions",
        "/api/1/positions/_merge",
        "/api/1/positions/{position_id}",
        "/api/1/positions/r/{namespace}/{key}",
        "/api/1/positions/r/{namespace}/{key}/facts",
        "/api/1/positions/r/{namespace}/{key}/successors",
        "/api/1/positions/{position_id}/successors",
        "/api/1/positions/{position_id}/successors/{successor_id}",
        "/api/1/positions/{position_id}/predecessors",
        "/api/1/positions/r/{namespace}/{key}/predecessors",
        "/api/1/positions/r/{namespace}/{key}/pages",
        "/api/1/positions/{position_id}/pages",
        "/api/1/position-pages",
        "/api/1/persons",
        "/api/1/persons/_merge",
        "/api/1/persons/{person_id}",
        "/api/1/persons/r/{namespace}/{key}",
        "/api/1/persons/r/{namespace}/{key}/facts",
        "/api/1/tenures",
        "/api/1/tenures/_merge",
        "/api/1/tenures/{tenure_id}",
        "/api/1/tenures/r/{namespace}/{key}",
        "/api/1/tenures/r/{namespace}/{key}/facts",
        "/api/1/facts/{fact_id}",
        "/api/1/facts/_delete",
        "/api/1/body-types",
        "/api/1/body-types/{code}",
        "/api/1/position-types",
        "/api/1/position-types/{code}",
        "/api/1/regimes",
        "/api/1/regimes/{code}",
        "/api/1/rules",
        "/api/1/rules/{code}",
    }
    assert "ErrorResponse" in spec["components"]["schemas"]
    assert "HTTPBearer" in spec["components"]["securitySchemes"]
