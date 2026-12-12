import time
from collections.abc import AsyncIterator, Callable
from typing import Any

import jwt
import pytest
import pytest_asyncio
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi import FastAPI
from httpx2 import ASGITransport, AsyncClient
from jwt.algorithms import ECAlgorithm
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncConnection

from cadre import auth, settings
from cadre.app import HANDLERS
from cadre.auth import IAP_HEADER, IAP_ISSUER, AccountDep, OptionalAccountDep
from cadre.logic.account import get_account_by_email, hash_secret, rotate_secret
from cadre.model import Account, account_table

KID = "test-key"
KEY = ec.generate_private_key(ec.SECP256R1())
OTHER_KEY = ec.generate_private_key(ec.SECP256R1())

Headers = Callable[[str], dict[str, str]]


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def assertion(
    email: str | None = "ada@example.org",
    key: ec.EllipticCurvePrivateKey = KEY,
    kid: str = KID,
    **claims: Any,
) -> dict[str, str]:
    now = int(time.time())
    payload = {
        "aud": settings.IAP_AUDIENCES[0],
        "iss": IAP_ISSUER,
        "iat": now,
        "exp": now + 600,
        "sub": "accounts.google.com:1",
        "email": email,
        **claims,
    }
    payload = {k: v for k, v in payload.items() if v is not None}
    token = jwt.encode(payload, key, algorithm="ES256", headers={"kid": kid})
    return {IAP_HEADER: token}


@pytest.fixture(autouse=True)
def google_keys(monkeypatch: pytest.MonkeyPatch) -> None:
    jwk = ECAlgorithm.to_jwk(KEY.public_key(), as_dict=True)
    keys = {"keys": [{**jwk, "kid": KID, "alg": "ES256", "use": "sig"}]}
    monkeypatch.setattr(auth.iap_keys.client, "fetch_data", lambda: keys)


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


@pytest.mark.asyncio
async def test_a_secret_or_an_iap_assertion_names_the_account(
    probe: AsyncClient, conn: AsyncConnection, account: Account, token: str
) -> None:
    for path in ("/required", "/optional"):
        response = await probe.get(path, headers=bearer(token))
        assert response.status_code == 200, response.text
        assert response.json() == account.id
    assert (await probe.get("/optional")).json() is None
    first = await probe.get("/required", headers=assertion())
    assert first.status_code == 200, first.text
    again = await probe.get("/optional", headers=assertion())
    assert again.json() == first.json()
    user = await get_account_by_email(conn, "ada@example.org")
    assert user is not None and user.id == first.json()
    assert user.kind == "user" and user.name == "ada@example.org"


@pytest.mark.asyncio
async def test_the_first_user_becomes_admin_and_later_ones_data_viewers(
    probe: AsyncClient, conn: AsyncConnection
) -> None:
    for email in ("ada@example.org", "bob@example.org"):
        response = await probe.get("/required", headers=assertion(email))
        assert response.status_code == 200, response.text
    ada = await get_account_by_email(conn, "ada@example.org")
    bob = await get_account_by_email(conn, "bob@example.org")
    assert ada is not None and ada.roles == ["admin"]
    assert bob is not None and bob.roles == ["data-viewer"]


@pytest.mark.parametrize(
    ("path", "headers", "audiences"),
    [
        ("/required", lambda secret: {}, None),
        ("/optional", lambda secret: bearer(secret + "x"), None),
        ("/optional", lambda secret: bearer("cadre_"), None),
        ("/optional", lambda secret: bearer("not-a-token"), None),
        ("/optional", lambda secret: {"Authorization": "Basic dXNlcjpwdw=="}, None),
        ("/optional", lambda secret: {**bearer(secret), **assertion()}, None),
        ("/optional", lambda secret: {IAP_HEADER: "garbage"}, None),
        ("/optional", lambda secret: assertion(aud="/projects/9"), None),
        ("/optional", lambda secret: assertion(iss="https://example.org"), None),
        ("/optional", lambda secret: assertion(exp=int(time.time()) - 60), None),
        ("/optional", lambda secret: assertion(email=None), None),
        ("/optional", lambda secret: assertion(key=OTHER_KEY), None),
        ("/optional", lambda secret: assertion(key=OTHER_KEY, kid="other"), None),
        ("/optional", lambda secret: assertion(), []),
    ],
    ids=[
        "missing",
        "wrong-secret",
        "bare-prefix",
        "garbage",
        "not-bearer",
        "both",
        "iap-garbage",
        "iap-wrong-audience",
        "iap-wrong-issuer",
        "iap-expired",
        "iap-no-email",
        "iap-wrong-signature",
        "iap-unknown-key",
        "iap-no-audience-set",
    ],
)
@pytest.mark.asyncio
async def test_missing_or_invalid_credentials_are_unauthorized(
    probe: AsyncClient,
    conn: AsyncConnection,
    token: str,
    monkeypatch: pytest.MonkeyPatch,
    path: str,
    headers: Headers,
    audiences: list[str] | None,
) -> None:
    sent = headers(token)
    if audiences is not None:
        monkeypatch.setattr(settings, "IAP_AUDIENCES", audiences)
    response = await probe.get(path, headers=sent)
    assert response.status_code == 401, response.text
    body = response.json()
    assert set(body) == {"detail", "errors"} and body["errors"] == []
    assert await get_account_by_email(conn, "ada@example.org") is None


@pytest.mark.asyncio
async def test_a_disabled_account_is_refused_and_not_recreated(
    probe: AsyncClient, conn: AsyncConnection, account: Account, token: str
) -> None:
    assert (await probe.get("/required", headers=assertion())).status_code == 200
    stmt = update(account_table).values(disabled=True)
    await conn.execute(stmt)
    await conn.commit()
    for headers in (bearer(token), assertion()):
        assert (await probe.get("/optional", headers=headers)).status_code == 401
    emails = await conn.scalars(select(account_table.c.email))
    assert sorted(e for e in emails if e) == ["ada@example.org"]


@pytest.mark.asyncio
async def test_rotation_replaces_a_secret(
    probe: AsyncClient, conn: AsyncConnection, account: Account, token: str
) -> None:
    rotated = await rotate_secret(conn, account.id)
    await conn.commit()
    assert rotated.startswith("cadre_") and rotated != token
    assert (await probe.get("/required", headers=bearer(token))).status_code == 401
    assert (await probe.get("/required", headers=bearer(rotated))).status_code == 200
    stored = await conn.scalar(
        select(account_table.c.secret).where(account_table.c.id == account.id)
    )
    assert stored == hash_secret(rotated)
