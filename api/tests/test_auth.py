from collections.abc import AsyncIterator, Callable

import jwt
import pytest
import pytest_asyncio
from fastapi import FastAPI
from httpx2 import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncConnection

from cadre import settings
from cadre.app import HANDLERS
from cadre.auth import AccountDep, OptionalAccountDep, issue_token
from cadre.logic.account import hash_secret, rotate_secret
from cadre.model import Account, account_table

Headers = Callable[[int, str], dict[str, str]]


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


@pytest_asyncio.fixture
async def probe() -> AsyncIterator[AsyncClient]:
    app = FastAPI(exception_handlers=HANDLERS)

    @app.get("/required")
    async def required(account: AccountDep) -> int:
        return account.id

    @app.get("/optional")
    async def optional(account: OptionalAccountDep) -> int | None:
        return None if account is None else account.id

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client


@pytest.mark.parametrize("kind", ["secret", "jwt"])
@pytest.mark.asyncio
async def test_a_secret_or_a_jwt_names_the_account(
    probe: AsyncClient, account: Account, token: str, kind: str
) -> None:
    sent = token if kind == "secret" else issue_token(account.id)
    for path in ("/required", "/optional"):
        response = await probe.get(path, headers=bearer(sent))
        assert response.status_code == 200, response.text
        assert response.json() == account.id
    assert (await probe.get("/optional")).json() is None


@pytest.mark.parametrize(
    ("path", "headers", "secret_key"),
    [
        ("/required", lambda id, secret: {}, None),
        ("/optional", lambda id, secret: bearer(secret + "x"), None),
        ("/optional", lambda id, secret: bearer("cadre_"), None),
        ("/optional", lambda id, secret: bearer("not-a-token"), None),
        ("/optional", lambda id, secret: {"Authorization": "Basic dXNlcjpwdw=="}, None),
        (
            "/optional",
            lambda id, secret: bearer(jwt.encode({"sub": str(id)}, "x" * 32, "HS256")),
            None,
        ),
        ("/optional", lambda id, secret: bearer(issue_token(id + 1)), None),
        ("/optional", lambda id, secret: bearer(issue_token(id)), ""),
        ("/optional", lambda id, secret: bearer(issue_token(id)), "short-key"),
    ],
    ids=[
        "missing",
        "wrong-secret",
        "bare-prefix",
        "garbage",
        "not-bearer",
        "jwt-wrong-signature",
        "jwt-unknown-account",
        "jwt-empty-key",
        "jwt-short-key",
    ],
)
@pytest.mark.asyncio
async def test_missing_or_invalid_credentials_are_unauthorized(
    probe: AsyncClient,
    account: Account,
    token: str,
    monkeypatch: pytest.MonkeyPatch,
    path: str,
    headers: Headers,
    secret_key: str | None,
) -> None:
    sent = headers(account.id, token)
    if secret_key is not None:
        monkeypatch.setattr(settings, "SECRET_KEY", secret_key)
    response = await probe.get(path, headers=sent)
    assert response.status_code == 401, response.text
    body = response.json()
    assert set(body) == {"detail", "errors"} and body["errors"] == []


@pytest.mark.asyncio
async def test_secrets_work_without_a_key_and_rotation_replaces_them(
    probe: AsyncClient,
    conn: AsyncConnection,
    account: Account,
    token: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "SECRET_KEY", "")
    assert (await probe.get("/required", headers=bearer(token))).status_code == 200
    rotated = await rotate_secret(conn, account.id)
    await conn.commit()
    assert rotated.startswith("cadre_") and rotated != token
    assert (await probe.get("/required", headers=bearer(token))).status_code == 401
    assert (await probe.get("/required", headers=bearer(rotated))).status_code == 200
    stored = await conn.scalar(
        select(account_table.c.secret).where(account_table.c.id == account.id)
    )
    assert stored == hash_secret(rotated)


@pytest.mark.parametrize("key", ["", "short-key"])
def test_no_jwt_is_issued_without_a_usable_secret_key(
    monkeypatch: pytest.MonkeyPatch, key: str
) -> None:
    monkeypatch.setattr(settings, "SECRET_KEY", key)
    with pytest.raises(ValueError):
        issue_token(1)
