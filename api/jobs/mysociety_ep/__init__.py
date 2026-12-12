"""Load EveryPolitician's national legislators into cadre through the API.

mySociety's EveryPolitician data, frozen in 2019, is read from GitHub. Every
legislature becomes a body and a "Member of" position, every person a person, and
every term a person sat in a chamber one tenure, folded from the memberships of that
term (a party switch is two memberships). Everything is keyed in the `mysociety-ep`
namespace with the Wikidata QID and the GND id as further records. QIDs are checked
against Wikidata for redirects, since items have been merged since 2019; a redirected
QID is attached along with its target. Persons dead for more than twenty years are not
imported, nor are their tenures. EP's facts go in at rank `research`, each carrying
the source string as `original_value` and the Popolo file at its version as
`source_url`, or the page a membership names for what was read from that membership.
Every value is cleaned by its FollowTheMoney type here, because one bad value rejects
a write whole. Re-running the job updates
what changed; the data never changes, so nothing is pruned.

The job runs as an account with the `data-editor` role, whose secret it sends as
`CADRE_API_TOKEN`. Country codes as arguments restrict a run:
`python -m jobs.mysociety_ep DE AD`.
"""

import json
import logging
import os
import re
import sys
from collections import Counter, defaultdict
from collections.abc import Iterable
from datetime import UTC, datetime
from functools import partial
from pathlib import Path
from typing import Any, NamedTuple

from followthemoney import model
from followthemoney.proxy import EntityProxy
from followthemoney.schema import Schema
from followthemoney.types import registry
from httpx2 import Client
from rigour.territories import get_territory

from cadet import CadreClient, Conflict, InvalidWrite, RecordRef

log = logging.getLogger("jobs.mysociety_ep")

GITHUB = (
    "https://raw.githubusercontent.com/everypolitician/everypolitician-data/master/"
)
# A file at the version the index names, as the source URL of the facts read from it.
GITHUB_BLOB = (
    "https://github.com/everypolitician/everypolitician-data/blob/{sha}/{path}"
)
WIKIDATA_API = "https://www.wikidata.org/w/api.php"
USER_AGENT = "cadre-mysociety-ep (https://opensanctions.org; info@opensanctions.org)"
NAMESPACE = "mysociety-ep"
TERRITORY_NAMESPACE = "rigour"
RANK = "research"
DEAD_YEARS = 20
# EP holds dates like 2951-08-24, which FollowTheMoney accepts as dates.
YEAR_MIN = 1800
WEBSITE_NOTES = {"website", "blog", "twitter", "facebook"}
QID = re.compile(r"^Q\d+$")
# The API's record key format.
KEY = re.compile(r"^[0-9a-zA-Z]([0-9a-zA-Z.-]*[0-9a-zA-Z])?$")
NAME_SPLIT = re.compile(r"<br\s*/?>")
EMAIL_SPLIT = re.compile(r"[/,]")
PHONE_SPLIT = re.compile(r",|/|\(\d\)")
PHONE_REMOVE = re.compile(r"(ex|ext|extension|fax|tel|:|-)", re.IGNORECASE)
ROOT = Path(__file__).parent.parent.parent
CACHE = Path(os.environ.get("CADRE_JOB_CACHE", ROOT / ".cache")) / "mysociety-ep"


def schema(name: str) -> Schema:
    schema = model.get(name)
    assert schema is not None, name
    return schema


PERSON = schema("Person")
BODY = schema("Organization")
POSITION = schema("Position")
OCCUPANCY = schema("Occupancy")

Facts = dict[str, list[dict[str, Any]]]


class Job(NamedTuple):
    """What one run carries through its writes: who it is, and what it did."""

    client: CadreClient
    # GitHub and Wikidata.
    http: Client
    today: str
    # Persons dead before this date are not imported.
    dead_cutoff: str
    counts: Counter[str]


def ref(key: str) -> RecordRef:
    return RecordRef(namespace=NAMESPACE, key=key)


def fetch(job: Job, path: str, sha: str | None = None) -> Any:
    """Read a file of the EP repository, through the cache when it has a sha."""
    if sha is None:
        response = job.http.get(GITHUB + path)
        response.raise_for_status()
        return response.json()
    cached = CACHE / f"{sha}-{Path(path).name}"
    if not cached.exists():
        CACHE.mkdir(parents=True, exist_ok=True)
        response = job.http.get(GITHUB + path)
        response.raise_for_status()
        cached.write_bytes(response.content)
    return json.loads(cached.read_bytes())


def resolve_qids(job: Job, qids: Iterable[str]) -> dict[str, str]:
    """Return the current QID for every given QID that Wikidata has redirected."""
    redirects: dict[str, str] = {}
    ids = sorted(set(qids))
    for start in range(0, len(ids), 50):
        params = {
            "action": "wbgetentities",
            "format": "json",
            "props": "info",
            "ids": "|".join(ids[start : start + 50]),
        }
        response = job.http.get(WIKIDATA_API, params=params)
        response.raise_for_status()
        for qid, entity in response.json().get("entities", {}).items():
            target = entity.get("redirects", {}).get("to")
            if target is not None:
                redirects[qid] = target
                job.counts["qids_redirected"] += 1
    return redirects


def territory_code(country_code: str) -> str | None:
    """Return the rigour code for an EP country code, or None when rigour lacks it."""
    code = country_code.lower().replace("--", "-")
    return code if get_territory(code) is not None else None


def cleaned(
    job: Job,
    schema: Schema,
    prop: str,
    raw: str,
    source_url: str,
    lang: str | None = None,
    original: str | None = None,
    proxy: EntityProxy | None = None,
) -> dict[str, Any] | None:
    """Return the fact for a source value, or None when it fails its type's cleaning.

    `original` is the source string when `raw` is a piece cut out of it.
    """
    property_ = schema.get(prop)
    assert property_ is not None, prop
    value = property_.type.clean(raw, proxy=proxy)
    if value is not None and property_.type == registry.date:
        plausible = YEAR_MIN <= int(value[:4]) <= int(job.today[:4])
        value = value if plausible else None
    if value is None:
        job.counts[f"dropped:{prop}"] += 1
        return None
    fact: dict[str, Any] = {
        "value": value,
        "original_value": original or raw,
        "source_url": source_url,
        "rank": RANK,
    }
    if lang is not None:
        fact["lang"] = registry.language.clean(lang)
    return fact


def add_fact(
    job: Job,
    schema: Schema,
    facts: Facts,
    prop: str,
    raw: Any,
    source_url: str,
    lang: str | None = None,
    original: str | None = None,
    proxy: EntityProxy | None = None,
) -> None:
    """Add the cleaned fact for a source value, once; nothing for an empty value."""
    if raw is None or not str(raw).strip():
        return
    value = str(raw).strip()
    fact = cleaned(job, schema, prop, value, source_url, lang, original, proxy)
    if fact is not None and fact not in facts[prop]:
        facts[prop].append(fact)


def person_facts(
    job: Job,
    person: dict[str, Any],
    territory: str,
    source_url: str,
    proxy: EntityProxy,
) -> Facts:
    facts: Facts = defaultdict(list)

    def add(
        prop: str, raw: Any, lang: str | None = None, original: str | None = None
    ) -> None:
        add_fact(job, PERSON, facts, prop, raw, source_url, lang, original, proxy)

    name = person.get("name") or ""
    for part in NAME_SPLIT.split(name):
        add("name", part, original=name)
    add("alias", person.get("sort_name"))
    for other in person.get("other_names", []):
        add("alias", other.get("name"), lang=other.get("lang"))
    add("firstName", person.get("given_name"))
    add("lastName", person.get("family_name"))
    add("birthDate", person.get("birth_date"))
    add("deathDate", person.get("death_date"))
    add("gender", person.get("gender"))
    for link in person.get("links", []):
        if link.get("note") in WEBSITE_NOTES:
            add("website", link.get("url"))
        elif link.get("note") == "Wikipedia (en)":
            add("wikipediaUrl", link.get("url"))
    emails = [person.get("email")]
    phones = []
    for contact in person.get("contact_details", []):
        if contact.get("type") == "email":
            emails.append(contact.get("value"))
        elif contact.get("type") == "phone":
            phones.append(contact.get("value"))
    for raw in emails:
        if raw:
            for email in EMAIL_SPLIT.split(raw):
                add("email", email.rstrip("."), original=raw)
    for raw in phones:
        if raw:
            for phone in PHONE_SPLIT.split(raw):
                add("phone", PHONE_REMOVE.sub("", phone), original=raw)
    # A member of a national parliament is a citizen, except in the UK, whose
    # parliaments seat citizens of other countries.
    add("country" if territory.startswith("gb") else "citizenship", territory)
    return dict(facts)


def same_as(person: dict[str, Any], redirects: dict[str, str]) -> list[RecordRef]:
    refs: list[RecordRef] = []
    for identifier in person.get("identifiers", []):
        scheme, key = identifier.get("scheme"), identifier.get("identifier", "")
        if scheme == "wikidata" and QID.match(key):
            refs.append(RecordRef(namespace="wikidata", key=key))
            if key in redirects:
                refs.append(RecordRef(namespace="wikidata", key=redirects[key]))
        elif scheme == "gnd" and KEY.match(key):
            refs.append(RecordRef(namespace="gnd", key=key))
    return refs


def long_dead(person: dict[str, Any], cutoff: str) -> bool:
    """Whether the person died before the cutoff, compared at the date's precision."""
    death_date = person.get("death_date")
    if not death_date:
        return False
    return bool(death_date < cutoff[: len(death_date)])


def tenures(
    job: Job, data: dict[str, Any], org_id: str, persons: set[str], source_url: str
) -> dict[str, dict[str, Any]]:
    """Return the tenure payloads by key: one per person and legislative period.

    What is read from one membership cites the page that membership names, when it
    names one; the term's own dates cite the file.
    """
    periods = {
        e["id"]: e
        for e in data.get("events", [])
        if e.get("classification") == "legislative period"
    }
    areas = {a["id"]: a.get("name") for a in data.get("areas", [])}
    parties = {o["id"]: o.get("name") for o in data.get("organizations", [])}
    groups: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for membership in data.get("memberships", []):
        if membership.get("organization_id") != org_id:
            continue
        if membership.get("role") != "member":
            log.warning("Unexpected role: %s", membership.get("role"))
            job.counts["memberships_other_role"] += 1
            continue
        person_id = membership.get("person_id")
        if person_id not in persons:
            continue
        groups[(person_id, membership["legislative_period_id"])].append(membership)
    payloads: dict[str, dict[str, Any]] = {}
    for (person_id, period_id), memberships in groups.items():
        period = periods.get(period_id, {})
        facts: Facts = defaultdict(list)
        add = partial(add_fact, job, OCCUPANCY, facts)
        add("periodStart", period.get("start_date"), source_url)
        add("periodEnd", period.get("end_date"), source_url)
        # A party switch is two memberships of one term, and the term runs across
        # them: a membership without a start began with the term, one without an end
        # is open, so only dates every membership carries bound the term.
        starts = [m.get("start_date") or "" for m in memberships]
        ends = [m.get("end_date") or "" for m in memberships]
        if all(starts):
            add("startDate", min(starts), source_url)
        if all(ends):
            add("endDate", max(ends), source_url)
        for membership in memberships:
            urls = [s.get("url") for s in membership.get("sources", []) if s.get("url")]
            cited = urls[0] if urls else source_url
            add("constituency", areas.get(membership.get("area_id")), cited)
            add("politicalGroup", parties.get(membership.get("on_behalf_of_id")), cited)
            for url in urls:
                add("sourceUrl", url, cited)
        key = f"tenure-{person_id}-{org_id}-{period_id.replace('/', '-')}"
        payloads[key] = {
            "person": ref(f"person-{person_id}"),
            "position": ref(f"member-{org_id}"),
            "facts": dict(facts),
        }
    return payloads


def write_legislature(
    job: Job, territory: str, legislature: dict[str, Any]
) -> Counter[str]:
    """Write one chamber: its body and position, its members and their tenures."""
    counts: Counter[str] = Counter()
    data = fetch(job, legislature["popolo"], legislature["sha"])
    orgs = [
        o
        for o in data.get("organizations", [])
        if o.get("classification") == "legislature"
    ]
    if len(orgs) != 1:
        log.warning("Expected one legislature, found %d: %s", len(orgs), legislature)
        job.counts["legislatures_skipped"] += 1
        return counts
    org = orgs[0]
    org_id, org_name = org["id"], org.get("name") or legislature["name"]
    file_url = GITHUB_BLOB.format(sha=legislature["sha"], path=legislature["popolo"])
    territory_ref = RecordRef(namespace=TERRITORY_NAMESPACE, key=territory)
    org_qids = [
        i["identifier"]
        for i in org.get("identifiers", [])
        if i.get("scheme") == "wikidata" and QID.match(i.get("identifier", ""))
    ]
    body = {
        "label": org_name,
        "body_type_code": "legislature",
        "territory": territory_ref,
        "expected_size": org.get("seats"),
        "same_as": [RecordRef(namespace="wikidata", key=q) for q in org_qids],
        "facts": {"name": [cleaned(job, BODY, "name", org_name, file_url)]},
    }
    job.client.write("bodies", ref(f"legislature-{org_id}"), body)
    label = f"Member of the {org_name}"
    position = {
        "label": label,
        "position_type_code": "legislature.member",
        "territory": territory_ref,
        "body": ref(f"legislature-{org_id}"),
        "facts": {"name": [cleaned(job, POSITION, "name", label, file_url)]},
    }
    job.client.write("positions", ref(f"member-{org_id}"), position)

    members = {
        m.get("person_id")
        for m in data.get("memberships", [])
        if m.get("organization_id") == org_id
    }
    candidates = [p for p in data.get("persons", []) if p.get("id") in members]
    redirects = resolve_qids(
        job,
        (
            i["identifier"]
            for p in candidates
            for i in p.get("identifiers", [])
            if i.get("scheme") == "wikidata" and QID.match(i.get("identifier", ""))
        ),
    )
    proxy = model.make_entity("Person")
    proxy.add("country", territory)
    written: set[str] = set()
    for person in candidates:
        if (person.get("name") or "").strip().lower() in ("", "unknown"):
            counts["persons_unnamed"] += 1
            continue
        if long_dead(person, job.dead_cutoff):
            counts["persons_dead"] += 1
            continue
        facts = person_facts(job, person, territory, file_url, proxy)
        if not facts.get("name"):
            counts["persons_unnamed"] += 1
            continue
        payload = {"same_as": same_as(person, redirects), "facts": facts}
        written.add(person["id"])
        try:
            response = job.client.write(
                "persons", ref(f"person-{person['id']}"), payload
            )
        except (InvalidWrite, Conflict) as exc:
            # A suppressed person takes no writes and a restricted or suppressed one
            # no merges; their tenures still go in, so a new office is seen.
            log.warning("Person %s refused: %s", person["id"], exc.detail)
            counts["persons_refused"] += 1
            continue
        counts["persons_created" if response.status_code == 201 else "persons"] += 1
    for key, payload in tenures(job, data, org_id, written, file_url).items():
        response = job.client.write("tenures", ref(key), payload)
        counts["tenures_created" if response.status_code == 201 else "tenures"] += 1
    log.info(
        "%s %s: %s",
        territory,
        org_name,
        ", ".join(f"{k}={v}" for k, v in sorted(counts.items())),
    )
    return counts


def run(job: Job, country_codes: set[str] | None = None) -> Counter[str]:
    """Write every legislature, or those of the given countries; returns the counts."""
    for country in fetch(job, "countries.json"):
        code = country["code"]
        if country_codes is not None and code not in country_codes:
            continue
        territory = territory_code(code)
        if territory is None:
            log.warning("No rigour territory for %s (%s)", code, country["name"])
            job.counts["countries_skipped"] += 1
            continue
        for legislature in country.get("legislatures", []):
            job.counts.update(write_legislature(job, territory, legislature))
            job.counts["legislatures"] += 1
    log.info(
        "EveryPolitician written: %s",
        ", ".join(f"{k}={v}" for k, v in sorted(job.counts.items())),
    )
    return job.counts


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    logging.getLogger("httpx2").setLevel(logging.WARNING)

    if not os.environ.get("CADRE_API_TOKEN"):
        raise SystemExit("CADRE_API_TOKEN is not set")
    today = datetime.now(UTC).date()
    cutoff = today.replace(year=today.year - DEAD_YEARS).isoformat()
    codes = {code.upper() for code in sys.argv[1:]} or None
    headers = {"User-Agent": USER_AGENT}
    with (
        CadreClient() as client,
        Client(timeout=120, headers=headers, follow_redirects=True) as http,
    ):
        job = Job(client, http, today.isoformat(), cutoff, Counter())
        run(job, codes)
