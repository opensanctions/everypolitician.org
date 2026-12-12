"""The client: one HTTP session to a cadre server, raw calls and the policy reads."""

import os
from collections.abc import Iterator
from datetime import date
from types import TracebackType
from typing import Any, Self

from httpx2 import BaseTransport, Client, Response
from pydantic_core import to_jsonable_python

from cadet.errors import raise_for_response
from cadet.shapes import (
    Body,
    BodyDetail,
    BodyHit,
    BodyType,
    BodyTypeHit,
    Match,
    Page,
    Person,
    PersonDetail,
    PersonExposure,
    PersonHit,
    Position,
    PositionDetail,
    PositionExposure,
    PositionHit,
    PositionType,
    PositionTypeHit,
    RecordRef,
    Regime,
    Rule,
    Shape,
    Tenure,
    TenureDetail,
    TenureExposure,
    TenureStatus,
    Territory,
    TerritoryDetail,
    TerritoryHit,
    TerritoryScope,
)

DEFAULT_URL = "https://api.everypolitician.org"
PAGE_SIZE = 1000

Params = dict[str, Any]


Filter = int | str | bool | list[int] | list[str] | None


def resource_path(resource: str, ref: int | RecordRef) -> str:
    """Return the path of a resource addressed by id or by one of its records."""
    if isinstance(ref, int):
        return f"{resource}/{ref}"
    return f"{resource}/r/{ref.namespace}/{ref.key}"


def territory_path(ref: int | str | RecordRef) -> str:
    """Return the path of a territory addressed by id, rigour code or record."""
    if isinstance(ref, str):
        ref = RecordRef(namespace="rigour", key=ref)
    return resource_path("territories", ref)


def filters(**values: Filter) -> Params:
    """Return the list filters given, each a query parameter that may repeat."""
    return {name: value for name, value in values.items() if value is not None}


def reconcile_query(
    names: list[str] | None,
    match: Match,
    limit: int,
    offset: int,
    **context: Any,
) -> dict[str, Any]:
    """Build the body of a reconcile query, leaving out the context not given."""
    query = {"names": names or [], "match": match, "limit": limit, "offset": offset}
    query.update({name: value for name, value in context.items() if value is not None})
    body: dict[str, Any] = to_jsonable_python(query)
    return body


class CadreClient:
    """A session with a cadre server, for jobs and anything else that reads the API.

    Every resource sits under `/api/1`, and paths given to this client are relative
    to that: `territories/12`, `rules/EU-AMLR-EXECUTIVE`. Territories, bodies,
    positions, persons and tenures carry integer ids and are also addressed by any of
    their records, `territories/r/wikidata/Q183`; body types, position types, regimes
    and rules are addressed by code alone and carry no records.

    Every call needs the secret of a job account, sent as the bearer token; its roles
    decide what it may read and write, and a job that reads holds `data-viewer`. Writes
    are `PATCH` by record key (`territories/r/rigour/de`) or by code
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
        `CADRE_API_TOKEN`. Without a token every call is refused as unauthorized.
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

    def write(self, resource: str, ref: RecordRef, json: Any) -> Response:
        """Create or update a record-addressed resource by one of its records.

        A key no resource holds creates one (201); otherwise the resource holding it
        is updated (200). `same_as` in the body attaches further records, merging the
        resources that hold them; `facts` adds facts to the record in `ref`.
        """
        return self.patch(resource_path(resource, ref), json)

    def delete(self, path: str, note: str | None = None) -> Response:
        """Delete the resource at `path`, freeing its records and codes for reuse.

        The API refuses (400) while any row still refers to the resource: a child
        territory, a body in it, a tenure naming one of its records. `note` says why,
        for the call's audit event; a write with a body sends it there instead, as
        `{"audit": {"note": ...}}`.
        """
        params = None if note is None else {"note": note}
        return self.request("DELETE", path, params=params)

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

    def reconcile[T: Shape](
        self, resource: str, shape: type[T], query: dict[str, Any]
    ) -> Page[T]:
        """Post a reconcile query for one resource type and read the page of hits.

        Reconciliation ranks candidates; it does not decide. A job reads the hits and
        decides for itself, by rule, model or person, whether one is the thing it has.
        The `reconcile_<resource>` methods build the query.
        """
        page = self.post(f"{resource}/_reconcile", query).json()
        return Page(
            results=[shape.model_validate(item) for item in page["results"]],
            total=page["total"],
            limit=page["limit"],
            offset=page["offset"],
        )

    def reconcile_persons(
        self,
        names: list[str] | None = None,
        *,
        territory: list[int] | None = None,
        territory_scope: TerritoryScope = TerritoryScope.below,
        adjacent: list[str] | None = None,
        like: RecordRef | None = None,
        match: Match = Match.any,
        limit: int = 100,
        offset: int = 0,
    ) -> Page[PersonHit]:
        """Rank persons by name, within territories, boosted by positions they hold.

        `adjacent` names neighbours as `resource:id`, such as `position:12` for a
        position the person is known to hold; resolve a record to its id first.
        `like` finds the doubles of an existing person and leaves it out.
        """
        query = reconcile_query(
            names,
            match,
            limit,
            offset,
            territory=territory,
            territory_scope=territory_scope,
            adjacent=adjacent,
            like=like,
        )
        return self.reconcile("persons", PersonHit, query)

    def reconcile_bodies(
        self,
        names: list[str] | None = None,
        *,
        territory: list[int] | None = None,
        territory_scope: TerritoryScope = TerritoryScope.below,
        adjacent: list[str] | None = None,
        like: RecordRef | None = None,
        match: Match = Match.any,
        limit: int = 100,
        offset: int = 0,
    ) -> Page[BodyHit]:
        """Rank bodies by name, within territories, boosted by parent, type or positions."""
        query = reconcile_query(
            names,
            match,
            limit,
            offset,
            territory=territory,
            territory_scope=territory_scope,
            adjacent=adjacent,
            like=like,
        )
        return self.reconcile("bodies", BodyHit, query)

    def reconcile_positions(
        self,
        names: list[str] | None = None,
        *,
        territory: list[int] | None = None,
        territory_scope: TerritoryScope = TerritoryScope.below,
        adjacent: list[str] | None = None,
        like: RecordRef | None = None,
        match: Match = Match.any,
        limit: int = 100,
        offset: int = 0,
    ) -> Page[PositionHit]:
        """Rank positions by name, within territories, boosted by body or type."""
        query = reconcile_query(
            names,
            match,
            limit,
            offset,
            territory=territory,
            territory_scope=territory_scope,
            adjacent=adjacent,
            like=like,
        )
        return self.reconcile("positions", PositionHit, query)

    def reconcile_territories(
        self,
        names: list[str] | None = None,
        *,
        territory: list[int] | None = None,
        territory_scope: TerritoryScope = TerritoryScope.below,
        adjacent: list[str] | None = None,
        like: RecordRef | None = None,
        match: Match = Match.any,
        limit: int = 100,
        offset: int = 0,
    ) -> Page[TerritoryHit]:
        """Rank territories by name or code, within territories, boosted by parent."""
        query = reconcile_query(
            names,
            match,
            limit,
            offset,
            territory=territory,
            territory_scope=territory_scope,
            adjacent=adjacent,
            like=like,
        )
        return self.reconcile("territories", TerritoryHit, query)

    def reconcile_body_types(
        self,
        names: list[str] | None = None,
        *,
        like: str | None = None,
        match: Match = Match.any,
        limit: int = 100,
        offset: int = 0,
    ) -> Page[BodyTypeHit]:
        """Rank body types by label, code, examples and description."""
        query = reconcile_query(names, match, limit, offset, like=like)
        return self.reconcile("body-types", BodyTypeHit, query)

    def reconcile_position_types(
        self,
        names: list[str] | None = None,
        *,
        like: str | None = None,
        match: Match = Match.any,
        limit: int = 100,
        offset: int = 0,
    ) -> Page[PositionTypeHit]:
        """Rank position types by label, code, examples and description.

        The input of alignment: a position's names against the types.
        """
        query = reconcile_query(names, match, limit, offset, like=like)
        return self.reconcile("position-types", PositionTypeHit, query)

    def get_person(self, ref: int | RecordRef) -> PersonDetail:
        """Read a person by id or by any of their records, with their live facts."""
        response = self.get(resource_path("persons", ref))
        return PersonDetail.model_validate_json(response.content)

    def all_persons(self) -> Iterator[Person]:
        for item in self.pages("persons"):
            yield Person.model_validate(item)

    def get_body(self, ref: int | RecordRef) -> BodyDetail:
        response = self.get(resource_path("bodies", ref))
        return BodyDetail.model_validate_json(response.content)

    def all_bodies(
        self,
        territory: int | list[int] | None = None,
        body_type: str | list[str] | None = None,
        parent: int | list[int] | None = None,
    ) -> Iterator[Body]:
        """Iterate over bodies, by territory id, body type code or parent body id."""
        params = filters(territory=territory, body_type=body_type, parent=parent)
        for item in self.pages("bodies", params=params):
            yield Body.model_validate(item)

    def get_position(self, ref: int | RecordRef) -> PositionDetail:
        response = self.get(resource_path("positions", ref))
        return PositionDetail.model_validate_json(response.content)

    def all_positions(
        self,
        territory: int | list[int] | None = None,
        body: int | list[int] | None = None,
        position_type: str | list[str] | None = None,
        aligned: bool | None = None,
    ) -> Iterator[Position]:
        """Iterate over positions, by territory id, body id or position type code.

        `aligned=False` is the queue of positions without a type.
        """
        params = filters(
            territory=territory, body=body, position_type=position_type, aligned=aligned
        )
        for item in self.pages("positions", params=params):
            yield Position.model_validate(item)

    def get_tenure(self, ref: int | RecordRef) -> TenureDetail:
        response = self.get(resource_path("tenures", ref))
        return TenureDetail.model_validate_json(response.content)

    def all_tenures(
        self,
        person: int | list[int] | None = None,
        position: int | list[int] | None = None,
        status: TenureStatus | list[TenureStatus] | None = None,
    ) -> Iterator[Tenure]:
        """Iterate over tenures, by person id, position id or stored status.

        The person and position filters match a tenure whose end names any record of
        the resource, so they follow merges.
        """
        statuses = [status] if isinstance(status, TenureStatus) else status
        values = None if statuses is None else [s.value for s in statuses]
        params = filters(person=person, position=position, status=values)
        for item in self.pages("tenures", params=params):
            yield Tenure.model_validate(item)

    def position_exposure(self, position_id: int) -> PositionExposure:
        """Read the rules, regimes and topics of a position."""
        response = self.get(f"positions/{position_id}/exposure")
        return PositionExposure.model_validate_json(response.content)

    def tenure_exposure(
        self, tenure_id: int, as_of: date | None = None
    ) -> TenureExposure:
        """Read what each rule says about a tenure on a day, today by default."""
        params = filters(as_of=None if as_of is None else as_of.isoformat())
        response = self.get(f"tenures/{tenure_id}/exposure", params=params)
        return TenureExposure.model_validate_json(response.content)

    def person_exposure(
        self,
        person_id: int,
        as_of: date | None = None,
        regime: str | list[str] | None = None,
    ) -> PersonExposure:
        """Read the regimes that apply to a person on a day and their retention.

        `regime` narrows the regimes answered and nothing else.
        """
        params = filters(
            as_of=None if as_of is None else as_of.isoformat(), regime=regime
        )
        response = self.get(f"persons/{person_id}/exposure", params=params)
        return PersonExposure.model_validate_json(response.content)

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
