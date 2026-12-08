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


@pytest.mark.parametrize(
    ("method", "path", "json"),
    [
        ("PATCH", "/api/1/territories/r/rigour/fr", {**GERMANY, "code": "fr"}),
        ("PATCH", DE, {"facts": NAMES}),
        ("DELETE", DE, None),
        ("PATCH", "/api/1/regimes/XX", REGIME),
        ("DELETE", f"{DE}/facts", None),
        ("DELETE", "/api/1/facts/{fact}", None),
        ("POST", "/api/1/facts/_delete", {"ids": ["{fact}"]}),
    ],
)
@pytest.mark.asyncio
async def test_an_anonymous_write_is_unauthorized(
    client: AsyncClient,
    anonymous_client: AsyncClient,
    method: str,
    path: str,
    json: Any,
) -> None:
    written = await client.patch(DE, json={**GERMANY, "facts": NAMES})
    fact = written.json()["facts"]["name"][0]["id"]
    if json is not None and json.get("ids"):
        json = {"ids": [fact]}
    response = await anonymous_client.request(method, path.format(fact=fact), json=json)
    assert response.status_code == 401, response.text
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
        ("data-editor", MUNICH_PATH, MUNICH, 201),
        ("data-editor", DE, {"label": "Deutschland"}, 403),
        ("data-editor", MUNICH_PATH, {**MUNICH, "same_as": [RIGOUR_DE]}, 403),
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
