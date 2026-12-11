import json

import pytest
from httpx2 import MockTransport

from cadet import (
    CadreClient,
    CadreError,
    Conflict,
    Forbidden,
    InvalidWrite,
    Level,
    NotFound,
    TenureStatus,
    TerritoryDetail,
    Unauthorized,
)
from tests.conftest import FakeApi


def test_bearer_token_is_sent_when_given(
    api: FakeApi, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("CADRE_API_TOKEN", raising=False)
    monkeypatch.setenv("CADRE_API_URL", "http://env")
    transport = MockTransport(api)
    with CadreClient(token="cadre_secret", transport=transport) as client:
        client.get("regimes/A")
    with CadreClient(transport=transport) as client:
        client.get("regimes/A")
    with_token, without = api.requests
    assert with_token.headers["Authorization"] == "Bearer cadre_secret"
    assert "Authorization" not in without.headers
    assert str(without.url) == "http://env/api/1/regimes/A"


@pytest.mark.parametrize(
    ("status", "cls"),
    [
        (400, InvalidWrite),
        (401, Unauthorized),
        (403, Forbidden),
        (404, NotFound),
        (409, Conflict),
        (500, CadreError),
    ],
)
def test_errors_carry_the_api_body(
    client: CadreClient, status: int, cls: type[CadreError]
) -> None:
    with pytest.raises(cls) as raised:
        client.get(f"status/{status}")
    error = raised.value
    assert (error.status, error.method, error.path) == (
        status,
        "GET",
        f"/api/1/status/{status}",
    )
    assert error.detail == f"Answered {status}"
    assert [e.loc for e in error.errors] == [["body", "label"]]
    assert (
        str(error)
        == f"{status} GET /api/1/status/{status}: Answered {status}\n  body.label: bad"
    )


def test_a_body_that_is_not_the_api_error_shape_is_the_detail(
    client: CadreClient,
) -> None:
    with pytest.raises(CadreError) as raised:
        client.get("broken")
    assert type(raised.value) is CadreError
    assert raised.value.status == 502
    assert raised.value.detail == "<html>Bad gateway</html>"
    assert raised.value.errors == []


def test_pages_walks_every_page_in_order(client: CadreClient, api: FakeApi) -> None:
    ids = [item["id"] for item in client.pages("territories", limit=2)]
    assert ids == [1, 2, 4]
    offsets = [r.url.params["offset"] for r in api.requests]
    assert offsets == ["0", "2"]
    assert [t.id for t in client.all_territories()] == [1, 2, 4]


def test_list_filters_are_query_parameters(client: CadreClient, api: FakeApi) -> None:
    assert [r.code for r in client.all_rules()] == ["A-1", "A-2", "B-1"]
    assert [r.code for r in client.all_rules(regime="B")] == ["B-1"]
    assert [r.code for r in client.all_rules(regime=["A", "B"])] == [
        "A-1",
        "A-2",
        "B-1",
    ]
    assert api.requests[-1].url.params.get_list("regime") == ["A", "B"]
    assert list(client.all_rules(regime="Z")) == []
    ended = [t.id for t in client.all_tenures(status=TenureStatus.ended)]
    assert ended == [1]
    assert api.requests[-1].url.params.get_list("status") == ["ended"]
    list(client.all_positions(territory=1, aligned=False))
    assert api.requests[-1].url.params.multi_items() >= [
        ("territory", "1"),
        ("aligned", "false"),
    ]


def test_get_territory_addresses_by_id_code_or_record(
    client: CadreClient, api: FakeApi
) -> None:
    by_id = client.get_territory(1)
    by_code = client.get_territory("de")
    by_record = client.get_territory(client.ref("ep", "1"))
    merged = client.get_territory(3)
    assert by_id == by_code == by_record == merged
    assert isinstance(by_id, TerritoryDetail)
    assert by_id.facts["name"][0].value == "Germany"
    paths = [r.url.path for r in api.requests]
    assert paths == [
        "/api/1/territories/1",
        "/api/1/territories/r/rigour/de",
        "/api/1/territories/r/ep/1",
        "/api/1/territories/3",
        "/api/1/territories/1",
    ]
    with pytest.raises(NotFound):
        client.get_territory("zz")


@pytest.mark.parametrize(
    ("method", "resource", "ref"),
    [
        ("get_person", "persons", ("wikidata", "Q24456217")),
        ("get_body", "bodies", ("wikidata", "Q154797")),
        ("get_position", "positions", ("mysociety-ep", "member-x")),
        ("get_tenure", "tenures", ("mysociety-ep", "tenure-x")),
    ],
)
def test_main_resources_are_read_by_id_or_record(
    client: CadreClient, api: FakeApi, method: str, resource: str, ref: tuple[str, str]
) -> None:
    read = getattr(client, method)
    by_id = read(1)
    by_record = read(client.ref(*ref))
    assert by_id == by_record
    assert by_id.id == 1
    assert by_id.facts["name"][0].value == "Germany"
    assert [r.url.path for r in api.requests] == [
        f"/api/1/{resource}/1",
        f"/api/1/{resource}/r/{ref[0]}/{ref[1]}",
    ]
    with pytest.raises(NotFound):
        read(99)
    assert next(item.id for item in getattr(client, f"all_{resource}")()) == 1


def test_reference_resources_are_read_by_code(client: CadreClient) -> None:
    assert client.get_regime("A").issuer_id == 1
    assert [t.type for t in client.get_rule("A-2").position_types] == [
        "government.head",
        "government.minister",
    ]
    assert client.get_body_type("central_bank").topics == ["gov.financial"]
    assert client.get_position_type("central_bank.board").role == "board_member"
    assert [b.code for b in client.all_body_types()] == ["central_bank"]
    assert [p.code for p in client.all_position_types()] == ["central_bank.board"]
    assert [r.code for r in client.all_regimes()] == ["A"]


def test_write_bodies_are_sent_as_plain_json(client: CadreClient) -> None:
    body = {
        "label": "Baden-Württemberg",
        "level": Level.regional,
        "parent": client.ref("rigour", "de"),
        "same_as": [client.ref("wikidata", "Q985")],
    }
    response = client.write("territories", client.ref("rigour", "de-bw"), body)
    assert response.status_code == 201
    assert response.request.url.path == "/api/1/territories/r/rigour/de-bw"
    assert response.json() == {
        "label": "Baden-Württemberg",
        "level": "regional",
        "parent": {"namespace": "rigour", "key": "de"},
        "same_as": [{"namespace": "wikidata", "key": "Q985"}],
    }


def test_a_delete_sends_its_note_as_a_query_parameter(client: CadreClient) -> None:
    noted = client.delete("persons/1", note="Duplicate of Q61053")
    assert noted.request.url.params["note"] == "Duplicate of Q61053"
    assert "note" not in client.delete("persons/1").request.url.params


def test_reconcile_posts_the_query_and_reads_the_page(
    client: CadreClient, api: FakeApi
) -> None:
    page = client.reconcile_persons(
        ["Olaf Scholz"],
        territory=[1],
        adjacent=["position:1"],
        like=client.ref("wikidata", "Q24456217"),
        limit=5,
    )
    assert page.total == 1 and page.limit == 5 and page.offset == 0
    assert page.results[0].label == "Kathrin Rösel" and page.results[0].score == 1.5
    assert api.requests[-1].url.path == "/api/1/persons/_reconcile"
    assert json.loads(api.requests[-1].content) == {
        "names": ["Olaf Scholz"],
        "match": "any",
        "territory": [1],
        "territory_scope": "below",
        "adjacent": ["position:1"],
        "like": {"namespace": "wikidata", "key": "Q24456217"},
        "limit": 5,
        "offset": 0,
    }
    types = client.reconcile_position_types(like="central_bank.board")
    assert types.results[0].code == "central_bank.board"
    assert json.loads(api.requests[-1].content) == {
        "names": [],
        "match": "any",
        "like": "central_bank.board",
        "limit": 100,
        "offset": 0,
    }
