"""Credentials, and the account that makes a call.

A job sends its secret as `Authorization: Bearer cadre_…`, looked up by its digest. A
user signs in through Google IAP on an EveryPolitician site, which forwards the IAP
assertion of each request as `x-goog-iap-jwt-assertion`; the assertion names the user
by email, and a user seen for the first time gets an account. A call sends one
credential or none, and a disabled account's credentials are refused.

The assertion's audience is a site backend, not this API: whoever holds one acts as its
user until it expires, minutes after IAP issued it. Verifying it is local work, against
Google's public keys, which are fetched rarely and cached.

Routes take the caller as an injected `Account`, never as an id or a header:
`AccountDep` where a call needs an account, `OptionalAccountDep` where an anonymous
caller is allowed too. What a caller may do is decided in `cadre.authz`.
"""

import threading
import time
from typing import Annotated

import jwt
from fastapi import Depends, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.security import APIKeyHeader, HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncConnection

from cadre import settings
from cadre.db import ConnDep
from cadre.exc import Unauthorized
from cadre.logic import account as account_logic
from cadre.model import Account

IAP_HEADER = "x-goog-iap-jwt-assertion"
IAP_ISSUER = "https://cloud.google.com/iap"
IAP_KEYS_URL = "https://www.gstatic.com/iap/verify/public_key-jwk"
IAP_ALGORITHM = "ES256"

bearer = HTTPBearer(auto_error=False)
iap = APIKeyHeader(name=IAP_HEADER, auto_error=False, scheme_name="IAP")


class IapKeys:
    """Google's IAP signing keys by key id, fetched rarely.

    Google rotates the keys rarely; a key id the cached set lacks fetches the set again,
    but at most once per `refresh` seconds, so assertions with made-up key ids cannot
    turn every request into a fetch.
    """

    def __init__(self, url: str, lifespan: int = 6 * 3600, refresh: int = 300) -> None:
        self.client = jwt.PyJWKClient(url, lifespan=lifespan)
        self.refresh = refresh
        self.refreshed = 0.0
        self.lock = threading.Lock()

    def get(self, kid: str) -> jwt.PyJWK | None:
        """Return the key with this id, or None. Blocks while it fetches."""
        keys = {k.key_id: k for k in self.client.get_signing_keys()}
        if kid in keys:
            return keys[kid]
        with self.lock:
            if time.monotonic() - self.refreshed < self.refresh:
                return None
            self.refreshed = time.monotonic()
        keys = {k.key_id: k for k in self.client.get_signing_keys(refresh=True)}
        return keys.get(kid)


iap_keys = IapKeys(IAP_KEYS_URL)


async def read_assertion(assertion: str) -> str:
    """Return the email an IAP assertion names, or raise `Unauthorized`."""
    if not settings.IAP_AUDIENCES:
        raise Unauthorized("IAP assertions are not accepted: no audience is set")
    try:
        kid = jwt.get_unverified_header(assertion).get("kid")
        key = await run_in_threadpool(iap_keys.get, kid) if kid else None
        if key is None:
            raise Unauthorized("The IAP assertion names no known key")
        claims = jwt.decode(
            assertion,
            key.key,
            algorithms=[IAP_ALGORITHM],
            audience=settings.IAP_AUDIENCES,
            issuer=IAP_ISSUER,
            options={"require": ["exp", "iat", "aud", "iss", "email"]},
        )
    except jwt.InvalidTokenError as exc:
        raise Unauthorized("Invalid IAP assertion") from exc
    email = claims["email"]
    if not isinstance(email, str) or not email:
        raise Unauthorized("The IAP assertion names no email")
    return email


async def resolve_credential(
    conn: AsyncConnection, secret: str | None, assertion: str | None
) -> Account:
    """Return the account a job secret or an IAP assertion names, or raise `Unauthorized`."""
    if secret is not None and assertion is not None:
        raise Unauthorized("Send a bearer token or an IAP assertion, not both")
    if assertion is not None:
        email = await read_assertion(assertion)
        account: Account | None = await account_logic.sign_in_user(conn, email)
    elif secret is not None and secret.startswith(account_logic.SECRET_PREFIX):
        account = await account_logic.get_account_by_secret(conn, secret)
    else:
        raise Unauthorized("Invalid bearer token")
    if account is None:
        raise Unauthorized("The bearer token names no account")
    if account.disabled:
        raise Unauthorized(f"Account {account.id} is disabled")
    return account


async def get_account(
    request: Request,
    conn: ConnDep,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
    assertion: Annotated[str | None, Depends(iap)],
) -> Account | None:
    """Return the account the call's credential names, or None when it sends none."""
    if credentials is None and request.headers.get("authorization"):
        # The scheme hands back None for a header it cannot parse as well as for none.
        raise Unauthorized("Malformed Authorization header")
    secret = None if credentials is None else credentials.credentials
    if secret is None and assertion is None:
        return None
    return await resolve_credential(conn, secret, assertion)


OptionalAccountDep = Annotated[Account | None, Depends(get_account)]


async def require_account(account: OptionalAccountDep) -> Account:
    """Return the calling account, or raise `Unauthorized` when there is none."""
    if account is None:
        raise Unauthorized("This call needs a bearer token or an IAP assertion")
    return account


AccountDep = Annotated[Account, Depends(require_account)]
