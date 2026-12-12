"""cadet, the client library, mirrors the API's read shapes exactly."""

from enum import StrEnum
from typing import Any

import pytest
from httpx2 import AsyncClient
from pydantic import BaseModel

from cadet import shapes


async def components(client: AsyncClient) -> dict[str, Any]:
    spec = (await client.get("/openapi.json")).json()
    schemas: dict[str, Any] = spec["components"]["schemas"]
    return schemas


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("shape", "component"),
    [
        (shapes.RecordRead, "RecordRead"),
        (shapes.FactRead, "FactRead"),
        (shapes.Territory, "TerritoryRead"),
        (shapes.TerritoryDetail, "TerritoryDetail"),
        (shapes.Regime, "Regime"),
        (shapes.RuleLink, "RuleLink"),
        (shapes.Rule, "RuleRead"),
        (shapes.BodyType, "BodyType"),
        (shapes.PositionType, "PositionType"),
        (shapes.Person, "PersonRead"),
        (shapes.PersonDetail, "PersonDetail"),
        (shapes.Body, "BodyRead"),
        (shapes.BodyDetail, "BodyDetail"),
        (shapes.Position, "PositionRead"),
        (shapes.PositionDetail, "PositionDetail"),
        (shapes.Tenure, "TenureRead"),
        (shapes.TenureDetail, "TenureDetail"),
        (shapes.TerritoryHit, "TerritoryHit"),
        (shapes.BodyHit, "BodyHit"),
        (shapes.PositionHit, "PositionHit"),
        (shapes.PersonHit, "PersonHit"),
        (shapes.BodyTypeHit, "BodyTypeHit"),
        (shapes.PositionTypeHit, "PositionTypeHit"),
        (shapes.PositionExposure, "PositionExposure"),
        (shapes.RuleWindow, "RuleWindow"),
        (shapes.Retention, "Retention"),
        (shapes.TenureExposure, "TenureExposure"),
        (shapes.RegimeExposure, "RegimeExposure"),
        (shapes.PersonExposure, "PersonExposure"),
    ],
)
async def test_cadet_shapes_have_the_fields_the_api_answers(
    client: AsyncClient, shape: type[BaseModel], component: str
) -> None:
    schema = (await components(client))[component]
    assert set(shape.model_fields) == set(schema["properties"])


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "enum",
    [
        shapes.Level,
        shapes.Status,
        shapes.Scope,
        shapes.Role,
        shapes.Rank,
        shapes.TenureStatus,
        shapes.PersonStatus,
        shapes.Match,
        shapes.TerritoryScope,
        shapes.WindowState,
        shapes.Discard,
    ],
)
async def test_cadet_enums_have_the_values_the_api_answers(
    client: AsyncClient, enum: type[StrEnum]
) -> None:
    schema = (await components(client))[enum.__name__]
    assert {e.value for e in enum} == set(schema["enum"])
