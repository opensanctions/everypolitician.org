"""Load rigour's territory set into cadre through the API.

Every territory is addressed by its code in the `rigour` namespace. Every other
identifier rigour holds for it is attached as a record too: its other codes and its
ISO alpha-3 code in `rigour`, its QID and the QIDs of similar or predecessor items in
`wikidata`. Parents are written before their children. Rigour's names go in as
facts of rank `research`, since rigour is curated reference data. rigour is the truth
for territory names: after each write, any live name, alias or weak alias that the
write didn't send is retired, whoever wrote it.
Re-running the job updates what changed and leaves the rest alone.

The job runs as an account with the `policy-editor` role, whose secret it sends as
`CADRE_API_TOKEN`.
"""

import asyncio
import logging
import os
from functools import cache
from typing import Any, NamedTuple

from followthemoney.types import registry
from httpx2 import AsyncClient
from rigour._core import territories_jsonl
from rigour.data import iter_jsonl_text
from rigour.territories import get_territories
from rigour.territories.territory import Territory

log = logging.getLogger("jobs.territory_base")

API_URL = os.environ.get("CADRE_API_URL", "http://localhost:8000")
API_TOKEN = os.environ.get("CADRE_API_TOKEN", "")
NAMESPACE = "rigour"
RANK = "research"
# The properties the job owns on every territory, whoever wrote them.
MANAGED = ("name", "alias", "weakAlias")


@cache
def rigour_names() -> dict[str, tuple[list[str], list[str]]]:
    """Return each territory's strong and weak names, by code.

    rigour keeps them in its raw territory data only, not on `Territory`.
    """
    return {
        data["code"]: (data.get("names_strong", []), data.get("names_weak", []))
        for data in iter_jsonl_text(territories_jsonl())
    }


def names(territory: Territory) -> dict[str, list[str]]:
    """Return the territory's names by FtM property, each value once."""
    strong, weak = rigour_names().get(territory.code, ([], []))
    by_prop = {
        "name": [territory.name, territory.full_name],
        "alias": strong,
        "weakAlias": weak,
    }
    return {
        prop: list(dict.fromkeys(v for v in values if v))
        for prop, values in by_prop.items()
    }


def same_as(territory: Territory) -> list[dict[str, str]]:
    codes = sorted(territory.codes - {territory.code})
    refs = [{"namespace": NAMESPACE, "key": code} for code in codes]
    refs.extend({"namespace": "wikidata", "key": qid} for qid in sorted(territory.qids))
    return refs


def payload(territory: Territory) -> dict[str, Any]:
    data: dict[str, Any] = {
        "code": territory.code,
        "label": territory.name,
        "level": territory.level,
        "is_country": territory.is_country,
        "status": "historical" if territory.is_historical else "active",
        "same_as": same_as(territory),
        "facts": {
            prop: [{"value": value, "rank": RANK} for value in values]
            for prop, values in names(territory).items()
        },
    }
    if territory.parent is not None:
        data["parent"] = {"namespace": NAMESPACE, "key": territory.parent.code}
    return data


def dropped(response: dict[str, Any], sent: dict[str, list[str]]) -> list[int]:
    """Return the ids of live name facts in a response that the write didn't send.

    rigour is the truth for territory names, so this covers every author's facts of
    the managed properties and leaves other properties alone. Values are compared
    cleaned, as the API stores them.
    """
    kept = {
        (prop, registry.name.clean(value), None)
        for prop, values in sent.items()
        for value in values
    }
    return [
        fact["id"]
        for prop, facts in response["facts"].items()
        if prop in MANAGED
        for fact in facts
        if (prop, fact["value"], fact["lang"]) not in kept
    ]


class Job(NamedTuple):
    """What one run carries through its writes: who it is, and what it did."""

    client: AsyncClient
    headers: dict[str, str]
    # Territory code to whether the write created it.
    done: dict[str, bool]
    retired: list[int]


async def write(job: Job, territory: Territory) -> None:
    """Write a territory after its parent, then retire the names rigour dropped."""
    if territory.code in job.done:
        return
    if territory.parent is not None:
        await write(job, territory.parent)
    url = f"/api/1/territories/r/{NAMESPACE}/{territory.code}"
    response = await job.client.patch(url, json=payload(territory), headers=job.headers)
    if response.status_code >= 400:
        log.error("Write failed: %s %s", territory.code, response.text)
        response.raise_for_status()
    job.done[territory.code] = response.status_code == 201
    ids = dropped(response.json(), names(territory))
    if ids:
        retire = await job.client.post(
            "/api/1/facts/_delete", json={"ids": ids}, headers=job.headers
        )
        retire.raise_for_status()
        job.retired.extend(ids)


async def run(client: AsyncClient, token: str) -> tuple[int, int, int]:
    """Write every rigour territory.

    Returns how many territories were created and updated, and how many facts were
    retired.
    """
    headers = {"Authorization": f"Bearer {token}"}
    job = Job(client, headers, {}, [])
    for territory in get_territories():
        await write(job, territory)
    created = sum(job.done.values())
    updated = len(job.done) - created
    log.info(
        "Territories written: %d created, %d updated, %d facts retired",
        created,
        updated,
        len(job.retired),
    )
    return created, updated, len(job.retired)


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    logging.getLogger("httpx2").setLevel(logging.WARNING)

    if not API_TOKEN:
        raise SystemExit("CADRE_API_TOKEN is not set")

    async def main_async() -> None:
        async with AsyncClient(base_url=API_URL, timeout=30) as client:
            await run(client, API_TOKEN)

    asyncio.run(main_async())
