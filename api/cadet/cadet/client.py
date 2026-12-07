"""The client: one HTTP session to a cadre server, raw calls and the policy reads."""

import os
from collections.abc import Iterator
from types import TracebackType
from typing import Any, Self

from httpx2 import BaseTransport, Client, Response
from pydantic_core import to_jsonable_python

from cadet.errors import raise_for_response
from cadet.shapes import (
    BodyType,
    PositionType,
    RecordRef,
    Regime,
    Rule,
    Territory,
    TerritoryDetail,
)

DEFAULT_URL = "https://api.everypolitician.org"
PAGE_SIZE = 1000

Params = dict[str, Any]


def territory_path(ref: int | str | RecordRef) -> str:
    """Return the path of a territory addressed by id, rigour code or record."""
    if isinstance(ref, int):
        return f"territories/{ref}"
    if isinstance(ref, str):
        return f"territories/r/rigour/{ref}"
    return f"territories/r/{ref.namespace}/{ref.key}"


def filters(**values: str | list[str] | None) -> Params:
    """Return the list filters given, each a query parameter that may repeat."""
    return {name: value for name, value in values.items() if value is not None}


class CadreClient:
    """A session with a cadre server, for jobs and anything else that reads the API.

    Every resource sits under `/api/1`, and paths given to this client are relative
    to that: `territories/12`, `rules/EU-AMLR-EXECUTIVE`. Territories, bodies,
    positions, persons and tenures carry integer ids and are also addressed by any of
    their records, `territories/r/wikidata/Q183`; body types, position types, regimes
    and rules are addressed by code alone and carry no records.

    Reads are open; a write needs the secret of a job account, sent as the bearer
    token. Writes are `PATCH` by record key (`territories/r/rigour/de`) or by code
    (`rules/EU-AMLR-EXECUTIVE`), answering 201 when they created the resource and 200
    when they updated it. A write changes only the fields it gives, as in JSON Merge
    Patch: a field left out keeps its stored value, a field sent as null goes back to
    what a create would give it. References to other resources in a write body are
    records (`ref()`), never ids. A `facts` block adds facts to the record in the path;
    it only ever adds, and a fact already there is bumped rather than duplicated.

    Every non-2xx answer raises a `CadreError` carrying the API's `detail` and field
    errors; the subclasses in `cadet.errors` fix the statuses worth branching on.
    """

    def __init__(
        self,
        url: str | None = None,
        token: str | None = None,
        timeout: float = 30.0,
        transport: BaseTransport | None = None,
    ) -> None:
        """Open a session.

        `url` defaults to `CADRE_API_URL`, then the public server; `token` to
        `CADRE_API_TOKEN`. Without a token the session reads as an anonymous caller.
        `transport` lets tests answer requests in process.
        """
        if url is None:
            url = os.environ.get("CADRE_API_URL") or DEFAULT_URL
        if token is None:
            token = os.environ.get("CADRE_API_TOKEN") or None
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        self._http = Client(
            base_url=url.rstrip("/") + "/api/1/",
            headers=headers,
            timeout=timeout,
            transport=transport,
        )

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.close()

    def close(self) -> None:
        self._http.close()

    def ref(self, namespace: str, key: str) -> RecordRef:
        """Make a record reference, for addressing a resource or naming one in a write.

        Written as a value, the API resolves it to the resource holding that record now,
        so a reference survives the merges that move records.
        """
        return RecordRef(namespace=namespace, key=key)

    def request(
        self,
        method: str,
        path: str,
        *,
        json: Any = None,
        params: Params | None = None,
    ) -> Response:
        """Send one request and return the response, raising on any non-2xx answer.

        `json` may hold record references and enums anywhere in a plain dict; they are
        serialised as the API expects. A `GET` follows the redirect from a merged-away
        resource to its survivor; no other method does.
        """
        data = None if json is None else to_jsonable_python(json)
        response = self._http.request(
            method,
            path,
            json=data,
            params=params,
            follow_redirects=method == "GET",
        )
        raise_for_response(response)
        return response

    def get(self, path: str, *, params: Params | None = None) -> Response:
        return self.request("GET", path, params=params)

    def patch(self, path: str, json: Any) -> Response:
        """Create or update the resource at `path`: 201 when created, 200 otherwise."""
        return self.request("PATCH", path, json=json)

    def post(self, path: str, json: Any) -> Response:
        return self.request("POST", path, json=json)

    def delete(self, path: str) -> Response:
        """Delete the resource at `path`, freeing its records and codes for reuse.

        The API refuses (400) while any row still refers to the resource: a child
        territory, a body in it, a tenure naming one of its records.
        """
        return self.request("DELETE", path)

    def pages(
        self, path: str, *, params: Params | None = None, limit: int = PAGE_SIZE
    ) -> Iterator[dict[str, Any]]:
        """Iterate over every item of a listing, page by page, in the API's order.

        Lists carry a resource's columns and records but never its facts; read the
        resource for those. A filter whose value nothing holds yields nothing.
        """
        offset = 0
        while True:
            query = {**(params or {}), "limit": limit, "offset": offset}
            page = self.get(path, params=query).json()
            yield from page["results"]
            offset += limit
            if offset >= page["total"]:
                return

    def get_territory(self, ref: int | str | RecordRef) -> TerritoryDetail:
        """Read a territory by id, by rigour code or by any of its records.

        The answer carries the territory's records and its live facts across all of
        them. rigour is the truth for territory names: `name`, `alias` and `weakAlias`
        facts are rigour's for every territory it knows.
        """
        response = self.get(territory_path(ref))
        return TerritoryDetail.model_validate_json(response.content)

    def all_territories(self) -> Iterator[Territory]:
        """Iterate over every territory, in id order, without facts."""
        for item in self.pages("territories"):
            yield Territory.model_validate(item)

    def get_regime(self, code: str) -> Regime:
        response = self.get(f"regimes/{code}")
        return Regime.model_validate_json(response.content)

    def all_regimes(self) -> Iterator[Regime]:
        for item in self.pages("regimes"):
            yield Regime.model_validate(item)

    def get_rule(self, code: str) -> Rule:
        """Read a rule with the position types it covers."""
        response = self.get(f"rules/{code}")
        return Rule.model_validate_json(response.content)

    def all_rules(self, regime: str | list[str] | None = None) -> Iterator[Rule]:
        """Iterate over every rule, or the rules of any of the given regimes."""
        for item in self.pages("rules", params=filters(regime=regime)):
            yield Rule.model_validate(item)

    def get_body_type(self, code: str) -> BodyType:
        response = self.get(f"body-types/{code}")
        return BodyType.model_validate_json(response.content)

    def all_body_types(self) -> Iterator[BodyType]:
        for item in self.pages("body-types"):
            yield BodyType.model_validate(item)

    def get_position_type(self, code: str) -> PositionType:
        response = self.get(f"position-types/{code}")
        return PositionType.model_validate_json(response.content)

    def all_position_types(
        self,
        rule: str | list[str] | None = None,
        regime: str | list[str] | None = None,
    ) -> Iterator[PositionType]:
        """Iterate over position types: all, those any given rule links, or those any
        rule of a given regime links."""
        params = filters(rule=rule, regime=regime)
        for item in self.pages("position-types", params=params):
            yield PositionType.model_validate(item)
