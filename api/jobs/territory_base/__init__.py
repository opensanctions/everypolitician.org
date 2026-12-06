"""Load rigour's territory set into cadre through the API.

Every territory becomes a fixed territory addressed by the `rigour` namespace, with its
Wikidata QID attached as a second record. Parents are written before their children.
Re-running the job updates what changed and leaves the rest alone.
"""

import asyncio
import logging
import os
from typing import Any

from httpx2 import AsyncClient
from rigour.territories import get_territories
from rigour.territories.territory import Territory

log = logging.getLogger("jobs.territory_base")

API_URL = os.environ.get("CADRE_API_URL", "http://localhost:8000")
NAMESPACE = "rigour"


def payload(territory: Territory) -> dict[str, Any]:
    data: dict[str, Any] = {
        "code": territory.code,
        "label": territory.name,
        "level": territory.level,
        "is_country": territory.is_country,
        "is_fixed": True,
        "status": "historical" if territory.is_historical else "active",
        "same_as": [{"namespace": "wikidata", "key": territory.qid}],
    }
    if territory.parent is not None:
        data["parent"] = {"namespace": NAMESPACE, "key": territory.parent.code}
    return data


async def write(
    client: AsyncClient, territory: Territory, done: dict[str, bool]
) -> None:
    """Write a territory after its parent, recording whether it was created."""
    if territory.code in done:
        return
    if territory.parent is not None:
        await write(client, territory.parent, done)
    url = f"/api/v1/territories/r/{NAMESPACE}/{territory.code}"
    response = await client.put(url, json=payload(territory))
    if response.status_code >= 400:
        log.error("Write failed: %s %s", territory.code, response.text)
        response.raise_for_status()
    done[territory.code] = response.status_code == 201


async def run(client: AsyncClient) -> tuple[int, int]:
    """Write every rigour territory; returns how many were created and updated."""
    done: dict[str, bool] = {}
    for territory in get_territories():
        await write(client, territory, done)
    created = sum(done.values())
    log.info(
        "Territories written: %d created, %d updated", created, len(done) - created
    )
    return created, len(done) - created


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    logging.getLogger("httpx2").setLevel(logging.WARNING)

    async def main_async() -> None:
        async with AsyncClient(base_url=API_URL, timeout=30) as client:
            await run(client)

    asyncio.run(main_async())
