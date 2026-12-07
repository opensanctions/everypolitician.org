import json
import re
from collections.abc import Iterator
from typing import Any

import pytest
from httpx2 import MockTransport, QueryParams, Request, Response

from cadet import CadreClient

T = "2026-12-07T10:00:00Z"
STAMPS = {"created_at": T, "updated_at": T, "changed_at": T}
RECORD = {"created_at": T, "updated_at": T}


def record(namespace: str, key: str) -> dict[str, Any]:
    return {"namespace": namespace, "key": key, **RECORD}


def territory(id: int, code: str, parent_id: int | None = None) -> dict[str, Any]:
    return {
        "id": id,
        "code": code,
        "label": code.upper(),
        "level": "national" if parent_id is None else "regional",
        "is_country": parent_id is None,
        "parent_id": parent_id,
        "status": "active",
        "population": None,
        **STAMPS,
        "records": [record("ep", str(id)), record("rigour", code)],
    }


def rule(code: str, regime: str, types: list[str]) -> dict[str, Any]:
    return {
        "code": code,
        "regime_code": regime,
        "label": code,
        "citation": None,
        "quote": None,
        "levels": ["national"],
        "min_population": None,
        "after_office_minimum": 365,
        "max_retention": None,
        "scope": "domestic",
        **STAMPS,
        "position_types": [{"type": t, "note": None} for t in types],
    }


FACT = {
    "id": 7,
    "namespace": "rigour",
    "key": "de",
    "value": "Germany",
    "original_value": None,
    "lang": None,
    "source_url": None,
    "origin": None,
    "rank": "research",
    "author": 1,
    **RECORD,
}

TERRITORIES = [territory(1, "de"), territory(2, "de-bw", 1), territory(4, "fr")]
# Territory 3 was merged into 1.
MERGED = {3: 1}
REGIMES: list[dict[str, Any]] = [
    {
        "code": "A",
        "label": "Regime A",
        "summary": None,
        "description": None,
        "issuer_id": 1,
        "source_url": None,
        **STAMPS,
    }
]
RULES = [
    rule("A-1", "A", ["head_of_state"]),
    rule("A-2", "A", ["government.head", "government.minister"]),
    rule("B-1", "B", ["government.minister"]),
]
BODY_TYPES: list[dict[str, Any]] = [
    {
        "code": "central_bank",
        "label": "Central bank",
        "description": None,
        "topics": ["gov.financial"],
        "examples": ["Bundesbank"],
        **STAMPS,
    }
]
POSITION_TYPES: list[dict[str, Any]] = [
    {
        "code": "central_bank.board",
        "body_type_code": "central_bank",
        "role": "board_member",
        "label": "Central bank board member",
        "description": None,
        "topics": [],
        "examples": [],
        **STAMPS,
    }
]

# Sample payloads by read shape, as the API answers them.
SAMPLES: dict[str, dict[str, Any]] = {
    "Territory": TERRITORIES[0],
    "TerritoryDetail": {**TERRITORIES[0], "facts": {"name": [FACT]}},
    "Regime": REGIMES[0],
    "Rule": RULES[0],
    "RuleLink": RULES[0]["position_types"][0],
    "BodyType": BODY_TYPES[0],
    "PositionType": POSITION_TYPES[0],
    "FactRead": FACT,
    "RecordRead": record("rigour", "de"),
    "RecordRef": {"namespace": "rigour", "key": "de"},
}

BY_CODE = {
    "regimes": REGIMES,
    "rules": RULES,
    "body-types": BODY_TYPES,
    "position-types": POSITION_TYPES,
}


def error(status: int, detail: str, errors: list[dict[str, Any]]) -> Response:
    return Response(status, json={"detail": detail, "errors": errors})


def page(items: list[dict[str, Any]], params: QueryParams) -> Response:
    limit = int(params.get("limit", 100))
    offset = int(params.get("offset", 0))
    body = {
        "results": items[offset : offset + limit],
        "total": len(items),
        "limit": limit,
        "offset": offset,
    }
    return Response(200, json=body)


class FakeApi:
    """Answers like the API for a few canned resources and records every request."""

    def __init__(self) -> None:
        self.requests: list[Request] = []

    def __call__(self, request: Request) -> Response:
        self.requests.append(request)
        path = request.url.path.removeprefix("/api/1/")
        params = request.url.params
        if request.method == "PATCH":
            return Response(201, json=json.loads(request.content))
        if path == "territories":
            return page(TERRITORIES, params)
        if path == "rules":
            regimes = params.get_list("regime")
            rules = [r for r in RULES if not regimes or r["regime_code"] in regimes]
            return page(rules, params)
        if path in BY_CODE:
            return page(BY_CODE[path], params)
        if match := re.fullmatch(r"territories/(\d+)", path):
            id = int(match.group(1))
            if id in MERGED:
                location = f"/api/1/territories/{MERGED[id]}"
                return Response(301, headers={"Location": location})
            return self.territory(lambda t: t["id"] == id)
        if match := re.fullmatch(r"territories/r/([^/]+)/([^/]+)", path):
            ref = {"namespace": match.group(1), "key": match.group(2)}
            return self.territory(
                lambda t: any(
                    r["namespace"] == ref["namespace"] and r["key"] == ref["key"]
                    for r in t["records"]
                )
            )
        if match := re.fullmatch(r"([a-z-]+)/([^/]+)", path):
            resource, code = match.groups()
            for item in BY_CODE.get(resource, []):
                if item["code"] == code:
                    return Response(200, json=item)
        if match := re.fullmatch(r"status/(\d+)", path):
            status = int(match.group(1))
            errors = [{"loc": ["body", "label"], "msg": "bad", "type": "invalid"}]
            return error(status, f"Answered {status}", errors)
        if path == "broken":
            return Response(502, text="<html>Bad gateway</html>")
        return error(404, "No such thing", [])

    def territory(self, matches: Any) -> Response:
        for item in TERRITORIES:
            if matches(item):
                return Response(200, json={**item, "facts": {"name": [FACT]}})
        return error(404, "No such territory", [])


@pytest.fixture
def api() -> FakeApi:
    return FakeApi()


@pytest.fixture
def client(api: FakeApi) -> Iterator[CadreClient]:
    with CadreClient("http://test", "cadre_secret", transport=MockTransport(api)) as c:
        yield c
