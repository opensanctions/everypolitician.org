import re
from typing import Any

import pytest
from httpx2 import AsyncClient

from tests.conftest import ClientFactory

GERMANY: dict[str, Any] = {"code": "de", "label": "Germany", "level": "national"}
NAMES: dict[str, Any] = {"name": [{"value": "Germany"}]}
DE = "/api/1/territories/r/rigour/de"
RIGOUR_DE = {"namespace": "rigour", "key": "de"}
REGIME: dict[str, Any] = {
    "label": "Test regime",
    "issuer": {"namespace": "rigour", "key": "de"},
}
MUNICH: dict[str, Any] = {
    "label": "Munich",
    "level": "municipal",
    "parent": {"namespace": "rigour", "key": "de"},
}
MUNICH_PATH = "/api/1/territories/r/geonames/2867714"


async def write_routes(client: AsyncClient) -> list[tuple[str, str]]:
    spec = (await client.get("/openapi.json")).json()
    return [
        (method.upper(), path)
        for path, item in spec["paths"].items()
        for method in item
        if method != "get" and not path.endswith("/_reconcile")
    ]


def placeholder(match: re.Match[str]) -> str:
    return "1" if match.group(1).endswith("_id") else "x"


@pytest.mark.asyncio
async def test_every_write_route_refuses_an_anonymous_caller(
    client: AsyncClient, anonymous_client: AsyncClient
) -> None:
    written = await client.patch(DE, json={**GERMANY, "facts": NAMES})
    routes = await write_routes(client)
    assert len(routes) > 30
    for method, path in routes:
        url = re.sub(r"\{(\w+)\}", placeholder, path)
        json: dict[str, Any] | None = {} if method in ("POST", "PATCH") else None
        response = await anonymous_client.request(method, url, json=json)
        assert response.status_code == 401, f"{method} {path}: {response.text}"
        assert response.json()["errors"] == []
    assert (await client.get(DE)).json() == written.json()


@pytest.mark.parametrize(
    ("role", "path", "json", "status"),
    [
        ("data-editor", "/api/1/regimes/XX", REGIME, 403),
        (
            "data-editor",
            "/api/1/territories/r/rigour/fr",
            {**GERMANY, "code": "fr"},
            403,
        ),
        (
            "policy-editor",
            "/api/1/territories/r/rigour/fr",
            {**GERMANY, "code": "fr"},
            201,
        ),
        ("policy-editor", "/api/1/regimes/XX", REGIME, 201),
        ("data-editor", MUNICH_PATH, MUNICH, 403),
        ("data-editor", DE, {"label": "Deutschland"}, 403),
        ("policy-editor", MUNICH_PATH, MUNICH, 201),
    ],
)
@pytest.mark.asyncio
async def test_an_account_writes_only_what_its_roles_permit(
    client: AsyncClient,
    client_as: ClientFactory,
    role: str,
    path: str,
    json: dict[str, Any],
    status: int,
) -> None:
    await client.patch(DE, json=GERMANY)
    response = await (await client_as(role)).patch(path, json=json)
    assert response.status_code == status, response.text
    if status == 403:
        assert response.json()["errors"] == []


@pytest.mark.parametrize(
    "path", ["/api/1/territories", DE, f"{DE}/facts", "/api/1/regimes"]
)
@pytest.mark.asyncio
async def test_an_anonymous_read_succeeds(
    client: AsyncClient, anonymous_client: AsyncClient, path: str
) -> None:
    await client.patch(DE, json=GERMANY)
    response = await anonymous_client.get(path)
    assert response.status_code == 200, response.text
