"""Load the body types, position types, regimes and rules in `data/` into cadre.

The files are the source of truth: every item in them is written through the API with
every field the job owns, and every item the API holds that the files no longer list is
deleted. Writes go in
dependency order and deletes in reverse, so no reference ever dangles. Regime issuers
are rigour territories, so `territory_base` runs first.

The job runs as an account with the `policy-editor` role, whose secret it sends as
`CADRE_API_TOKEN`.
"""

import asyncio
import logging
import os
from collections import Counter
from pathlib import Path
from typing import Any

import yaml
from httpx2 import AsyncClient, Response

log = logging.getLogger("jobs.regime_data")

API_URL = os.environ.get("CADRE_API_URL", "http://localhost:8000")
API_TOKEN = os.environ.get("CADRE_API_TOKEN", "")
DATA_PATH = Path(__file__).parent.parent.parent / "data"
TERRITORY_NAMESPACE = "rigour"
PAGE_SIZE = 1000

# Write order; deletes run the other way.
RESOURCES = ["body-types", "position-types", "regimes", "rules"]

# Every field the job owns, by resource. Writes only change the fields they give, so a
# field missing from a file is sent as null to clear it.
FIELDS = {
    "body-types": ["label", "description", "topics", "examples"],
    "position-types": [
        "body_type_code",
        "role",
        "label",
        "description",
        "topics",
        "examples",
    ],
    "regimes": ["label", "summary", "description", "issuer", "source_url"],
    "rules": [
        "regime_code",
        "label",
        "citation",
        "quote",
        "levels",
        "min_population",
        "after_office_minimum",
        "max_retention",
        "scope",
        "position_types",
    ],
}


def read_data(path: Path) -> dict[str, dict[str, dict[str, Any]]]:
    """Read the files into API payloads, by resource and code."""
    items: dict[str, dict[str, dict[str, Any]]] = {r: {} for r in RESOURCES}
    with open(path / "types.yml") as fh:
        types = yaml.safe_load(fh)
    for body_type in types["bodies"]:
        code = body_type.pop("code")
        items["body-types"][code] = body_type
    for position_type in types["positions"]:
        code = position_type.pop("code")
        items["position-types"][code] = position_type
    for regime_path in sorted((path / "regimes").glob("*.yml")):
        with open(regime_path) as fh:
            doc = yaml.safe_load(fh)
        regime = doc["regime"]
        code = regime.pop("code")
        issuer = regime.pop("issuer")
        regime["issuer"] = {"namespace": TERRITORY_NAMESPACE, "key": issuer}
        items["regimes"][code] = regime
        for rule in doc["rules"]:
            rule_code = rule.pop("code")
            items["rules"][rule_code] = {**rule, "regime_code": code}
    return items


def check(response: Response, what: str) -> None:
    if response.status_code >= 400:
        log.error("Request failed: %s %s", what, response.text)
        response.raise_for_status()


async def list_codes(
    client: AsyncClient, headers: dict[str, str], resource: str
) -> set[str]:
    codes: set[str] = set()
    offset = 0
    while True:
        params = {"limit": PAGE_SIZE, "offset": offset}
        response = await client.get(
            f"/api/1/{resource}", params=params, headers=headers
        )
        check(response, resource)
        page = response.json()
        codes.update(item["code"] for item in page["results"])
        offset += PAGE_SIZE
        if offset >= page["total"]:
            return codes


async def run(client: AsyncClient, token: str, path: Path = DATA_PATH) -> Counter[str]:
    """Write the files to the API and prune what they lack; returns counts by action."""
    headers = {"Authorization": f"Bearer {token}"}
    items = read_data(path)
    counts: Counter[str] = Counter()
    for resource in RESOURCES:
        for code, payload in items[resource].items():
            data = {name: payload.get(name) for name in FIELDS[resource]}
            response = await client.patch(
                f"/api/1/{resource}/{code}", json=data, headers=headers
            )
            check(response, f"{resource}/{code}")
            counts["created" if response.status_code == 201 else "updated"] += 1
    for resource in reversed(RESOURCES):
        listed = await list_codes(client, headers, resource)
        for code in sorted(listed - set(items[resource])):
            url = f"/api/1/{resource}/{code}"
            response = await client.delete(url, headers=headers)
            check(response, f"{resource}/{code}")
            counts["deleted"] += 1
    log.info(
        "Regime data written: %d created, %d updated, %d deleted",
        counts["created"],
        counts["updated"],
        counts["deleted"],
    )
    return counts


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    logging.getLogger("httpx2").setLevel(logging.WARNING)

    if not API_TOKEN:
        raise SystemExit("CADRE_API_TOKEN is not set")

    async def main_async() -> None:
        async with AsyncClient(base_url=API_URL, timeout=30) as client:
            await run(client, API_TOKEN)

    asyncio.run(main_async())
