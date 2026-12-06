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
            "PATCH",
            "/api/1/territories/r/rigour/de",
            {"code": "de"},
            400,
            ["body", "label"],
        ),
        ("PATCH", "/api/1/territories/r/Rigour/de", GERMANY, 400, ["path"]),
        ("GET", "/api/1/territories/999", None, 404, None),
        ("GET", "/api/1/territories/r/rigour/xx", None, 404, None),
        ("GET", "/api/1/nothing", None, 404, None),
        ("DELETE", "/api/1/territories", None, 405, None),
        (
            "PATCH",
            "/api/1/body-types/court",
            {"label": "Court", "topics": ["gov.nonsense"]},
            400,
            ["body", "topics", 0],
        ),
        (
            "PATCH",
            "/api/1/position-types/court.judge",
            {"label": "Judge", "role": "member", "body_type_code": "court"},
            404,
            ["body", "body_type_code"],
        ),
        (
            "PATCH",
            "/api/1/bodies/r/wikidata/Q1",
            {"label": "X", "territory": {"namespace": "rigour", "key": "xx"}},
            404,
            ["body", "territory"],
        ),
        ("GET", "/api/1/bodies/999", None, 404, None),
        (
            "PATCH",
            "/api/1/positions/r/wikidata/Q1",
            {"territory": {"namespace": "rigour", "key": "de"}},
            400,
            ["body", "label"],
        ),
        (
            "PATCH",
            "/api/1/positions/r/wikidata/Q1/successors",
            {"note": "x"},
            400,
            ["body", "successor"],
        ),
        ("DELETE", "/api/1/positions/1/successors/2", None, 404, None),
        (
            "PATCH",
            "/api/1/positions/r/wikidata/Q1/pages",
            {"status": "attached"},
            400,
            ["body", "url"],
        ),
        ("GET", "/api/1/position-pages?status=read", None, 400, ["query", "status", 0]),
        ("PATCH", "/api/1/persons/r/wikidata/Q1", {}, 400, ["body", "label"]),
        ("DELETE", "/api/1/persons/r/wikidata/Q1", None, 404, None),
        (
            "PATCH",
            "/api/1/tenures/r/test/1",
            {"start_date": "yesterday"},
            400,
            ["body", "start_date"],
        ),
        (
            "PATCH",
            "/api/1/tenures/r/test/1",
            {
                "person": {"namespace": "wikidata", "key": "Q1"},
                "position": {"namespace": "wikidata", "key": "Q2"},
            },
            404,
            ["body", "person"],
        ),
        ("DELETE", "/api/1/territories/r/rigour/xx", None, 404, None),
        ("GET", "/api/1/rules/NOTHING", None, 404, None),
        (
            "PATCH",
            "/api/1/territories/r/rigour/de",
            {**GERMANY, "facts": {"name": [{"value": "Germany"}]}},
            401,
            None,
        ),
        ("DELETE", "/api/1/facts/1", None, 401, None),
        ("GET", "/api/1/territories/r/rigour/xx/facts", None, 404, ["path"]),
        ("DELETE", "/api/1/regimes/NOTHING", None, 404, None),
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
    await client.patch("/api/1/territories/r/rigour/de", json=GERMANY)
    response = await client.patch(
        "/api/1/territories/r/rigour/fr",
        json={
            **GERMANY,
            "code": "fr",
            "same_as": [{"namespace": "rigour", "key": "de"}],
        },
    )
    assert_error_shape(response, 409, ["body", "same_as", 0])
    assert "rigour/de" in response.json()["detail"]
