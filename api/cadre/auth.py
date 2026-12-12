"""Bearer credentials, and the account that makes a call.

Two kinds of credential arrive as `Authorization: Bearer <token>`. A job secret starts
with `cadre_` and is looked up by its digest. Anything else is an HS256 JWT signed with
`CADRE_SECRET_KEY`, naming the account as `sub`; the API verifies JWTs but does not
issue them, and refuses all of them while the key is unset or shorter than 32 chars. Both resolve to the same `Account`.

Routes take the caller as an injected `Account`, never as an id or a header:
`AccountDep` where a call needs an account, `OptionalAccountDep` where an anonymous
caller is allowed too.

What a caller may do is decided in `cadre.authz`, on top of the account resolved here.
"""

from typing import Annotated

import jwt
from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncConnection

from cadre import settings
from cadre.db import ConnDep
from cadre.exc import Unauthorized
from cadre.logic import account as account_logic
from cadre.model import Account

ALGORITHM = "HS256"
# HS256 is only as strong as its key; a shorter one counts as no key at all.
MIN_KEY_LENGTH = 32

bearer = HTTPBearer(auto_error=False)


def jwt_key() -> str | None:
    """Return the key JWTs are signed with, or None while none is set or it is too short."""
    key = settings.SECRET_KEY
    return key if len(key) >= MIN_KEY_LENGTH else None


def issue_token(account_id: int) -> str:
    """Sign a JWT naming an account.

    Tokens carry no expiry. Raises `ValueError` while no usable secret key is set.
    """
    key = jwt_key()
    if key is None:
        raise ValueError(f"CADRE_SECRET_KEY is unset or under {MIN_KEY_LENGTH} chars")
    claims = {"sub": str(account_id)}
    return jwt.encode(claims, key, algorithm=ALGORITHM)


def read_token(token: str) -> int:
    """Return the account id a JWT names, or raise `Unauthorized`."""
    key = jwt_key()
    if key is None:
        raise Unauthorized("JWTs are not accepted: no usable secret key is set")
    try:
        claims = jwt.decode(
            token,
            key,
            algorithms=[ALGORITHM],
            options={"require": ["sub"]},
        )
        return int(claims["sub"])
    except (jwt.InvalidTokenError, ValueError) as exc:
        raise Unauthorized("Invalid bearer token") from exc


async def resolve_credential(conn: AsyncConnection, token: str) -> Account:
    """Return the account a job secret or a JWT names, or raise `Unauthorized`."""
    if token.startswith(account_logic.SECRET_PREFIX):
        account = await account_logic.get_account_by_secret(conn, token)
    else:
        account = await account_logic.get_account(conn, read_token(token))
    if account is None:
        raise Unauthorized("The bearer token names no account")
    return account


async def get_account(
    request: Request,
    conn: ConnDep,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> Account | None:
    """Return the account a bearer token names, or None when the call sends none."""
    if credentials is None:
        # The scheme hands back None for a header it cannot parse as well as for none.
        if request.headers.get("authorization"):
            raise Unauthorized("Malformed Authorization header")
        return None
    return await resolve_credential(conn, credentials.credentials)


OptionalAccountDep = Annotated[Account | None, Depends(get_account)]


async def require_account(account: OptionalAccountDep) -> Account:
    """Return the calling account, or raise `Unauthorized` when there is none."""
    if account is None:
        raise Unauthorized("This call needs a bearer token")
    return account


AccountDep = Annotated[Account, Depends(require_account)]
