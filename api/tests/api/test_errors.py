from typing import Any

import pytest
from httpx2 import AsyncClient, Response

GERMANY: dict[str, Any] = {"code": "de", "label": "Germany", "level": "national"}


def assert_error_shape(response: Response, status: int, loc: list[Any] | None) -> None:
    assert response.status_code == status, response.text
    body = response.json()
    assert set(body) == {"detail", "errors"}
    assert isinstance(body["detail"], str) and body["detail"]
    if loc is None:
        assert body["errors"] == []
    else:
        assert body["errors"][0]["loc"] == loc
        assert set(body["errors"][0]) == {"loc", "msg", "type"}


@pytest.mark.parametrize(
    ("method", "path", "json", "status", "loc"),
    [
        (
            "PUT",
            "/api/v1/territories/r/rigour/de",
            {"code": "de"},
            400,
            ["body", "label"],
        ),
        ("PUT", "/api/v1/territories/r/Rigour/de", GERMANY, 400, ["path"]),
        ("GET", "/api/v1/territories/999", None, 404, None),
        ("GET", "/api/v1/territories/r/rigour/xx", None, 404, None),
        ("GET", "/api/v1/nothing", None, 404, None),
        ("DELETE", "/api/v1/territories", None, 405, None),
    ],
)
@pytest.mark.asyncio
async def test_every_error_has_the_one_shape(
    client: AsyncClient,
    method: str,
    path: str,
    json: Any,
    status: int,
    loc: list[Any] | None,
) -> None:
    response = await client.request(method, path, json=json)
    assert_error_shape(response, status, loc)


@pytest.mark.asyncio
async def test_conflict_names_the_record(client: AsyncClient) -> None:
    await client.put("/api/v1/territories/r/rigour/de", json=GERMANY)
    response = await client.put(
        "/api/v1/territories/r/rigour/fr",
        json={
            **GERMANY,
            "code": "fr",
            "same_as": [{"namespace": "rigour", "key": "de"}],
        },
    )
    assert_error_shape(response, 409, ["body", "same_as", 0])
    assert "rigour/de" in response.json()["detail"]
