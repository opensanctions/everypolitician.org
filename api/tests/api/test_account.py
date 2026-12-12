from typing import Any

import pytest
from httpx2 import AsyncClient

from cadre.model import Account
from tests.conftest import ClientFactory, bearer

ACCOUNTS = "/api/1/accounts"
TERRITORIES = "/api/1/territories"


@pytest.mark.parametrize("roles", [["data-viewer"], ["data-editor", "policy-editor"]])
@pytest.mark.asyncio
async def test_only_admin_manages_accounts(
    client_as: ClientFactory, account: Account, roles: list[str]
) -> None:
    caller = await client_as(*roles)
    for method, path, json in [
        ("GET", ACCOUNTS, None),
        ("GET", f"{ACCOUNTS}/{account.id}", None),
        ("POST", ACCOUNTS, {"name": "job"}),
        ("PATCH", f"{ACCOUNTS}/{account.id}", {"disabled": True}),
        ("POST", f"{ACCOUNTS}/{account.id}/_rotate", None),
    ]:
        response = await caller.request(method, path, json=json)
        assert response.status_code == 403, f"{method} {path}: {response.text}"


@pytest.mark.asyncio
async def test_a_created_job_holds_its_roles_and_signs_in_with_its_secret(
    client: AsyncClient,
) -> None:
    created = await client.post(ACCOUNTS, json={"name": "site"})
    assert created.status_code == 201, created.text
    job = created.json()
    assert job["kind"] == "job" and job["roles"] == ["data-viewer"]
    assert not job["disabled"] and job["email"] is None
    as_job = bearer(job["secret"])
    assert (await client.get(TERRITORIES, headers=as_job)).status_code == 200
    read = (await client.get(f"{ACCOUNTS}/{job['id']}")).json()
    assert read == {k: v for k, v in job.items() if k != "secret"}
    listed = (await client.get(ACCOUNTS)).json()
    assert [a["id"] for a in listed["results"]] == [1, job["id"]]

    rotated = await client.post(f"{ACCOUNTS}/{job['id']}/_rotate")
    assert rotated.status_code == 200, rotated.text
    assert (await client.get(TERRITORIES, headers=as_job)).status_code == 401
    as_rotated = bearer(rotated.json()["secret"])
    assert (await client.get(TERRITORIES, headers=as_rotated)).status_code == 200


@pytest.mark.asyncio
async def test_an_account_change_applies_from_its_next_request(
    client: AsyncClient,
) -> None:
    job = (await client.post(ACCOUNTS, json={"name": "job"})).json()
    as_job = bearer(job["secret"])
    germany = {"code": "de", "label": "Germany", "level": "national"}
    path = f"{TERRITORIES}/r/rigour/de"
    assert (await client.patch(path, json=germany, headers=as_job)).status_code == 403
    roles = {"roles": ["policy-editor", "data-viewer"]}
    changed = await client.patch(f"{ACCOUNTS}/{job['id']}", json=roles)
    assert changed.json()["roles"] == roles["roles"]
    assert (await client.patch(path, json=germany, headers=as_job)).status_code == 201
    disabled = await client.patch(f"{ACCOUNTS}/{job['id']}", json={"disabled": True})
    assert disabled.json()["disabled"] is True
    assert (await client.get(path, headers=as_job)).status_code == 401
    await client.patch(f"{ACCOUNTS}/{job['id']}", json={"disabled": False})
    assert (await client.get(path, headers=as_job)).status_code == 200


@pytest.mark.parametrize(
    "change",
    [{"roles": ["data-viewer"]}, {"disabled": True}],
    ids=["demoted", "disabled"],
)
@pytest.mark.asyncio
async def test_the_last_enabled_admin_cannot_be_taken_away(
    client: AsyncClient, account: Account, change: dict[str, Any]
) -> None:
    self_path = f"{ACCOUNTS}/{account.id}"
    refused = await client.patch(self_path, json=change)
    assert refused.status_code == 409, refused.text
    assert (await client.get(self_path)).json()["roles"] == ["admin"]
    other = (await client.post(ACCOUNTS, json={"name": "other"})).json()
    admin = {"roles": ["admin"]}
    await client.patch(f"{ACCOUNTS}/{other['id']}", json=admin)
    assert (await client.patch(self_path, json=change)).status_code == 200


@pytest.mark.parametrize(
    ("method", "path", "json", "status"),
    [
        ("POST", ACCOUNTS, {"name": "job", "roles": ["overlord"]}, 400),
        ("POST", ACCOUNTS, {"name": "job", "roles": ["anonymous"]}, 400),
        ("POST", ACCOUNTS, {"name": "job", "roles": []}, 400),
        ("POST", ACCOUNTS, {"name": ""}, 400),
        ("PATCH", f"{ACCOUNTS}/1", {"roles": ["overlord"]}, 400),
        ("PATCH", f"{ACCOUNTS}/99", {"disabled": True}, 404),
        ("POST", f"{ACCOUNTS}/99/_rotate", None, 404),
        ("GET", f"{ACCOUNTS}/99", None, 404),
    ],
)
@pytest.mark.asyncio
async def test_an_account_call_is_refused_on_an_unknown_role_or_account(
    client: AsyncClient,
    method: str,
    path: str,
    json: dict[str, Any] | None,
    status: int,
) -> None:
    response = await client.request(method, path, json=json)
    assert response.status_code == status, response.text


@pytest.mark.parametrize(
    "held", [["data-viewer"], ["data-editor"], ["admin"]], ids=lambda r: r[0]
)
@pytest.mark.asyncio
async def test_every_account_reads_itself_at_me(
    client: AsyncClient, client_as: ClientFactory, held: list[str]
) -> None:
    response = await (await client_as(*held)).get("/api/1/me")
    assert response.status_code == 200, response.text
    me = response.json()
    assert me["roles"] == held
    assert me == (await client.get(f"{ACCOUNTS}/{me['id']}")).json()
