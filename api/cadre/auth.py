"""Bearer credentials, and the account that makes a call.

Two kinds of credential arrive as `Authorization: Bearer <token>`. A job secret starts
with `cadre_` and is looked up by its digest. Anything else is an HS256 JWT signed with
`CADRE_SECRET_KEY`, naming the account as `sub`; the API verifies JWTs but does not
issue them. Both resolve to the same `Account`.

Routes take the caller as an injected `Account`, never as an id or a header:
`AccountDep` where a call needs an account, `OptionalAccountDep` where only some
writes do, in which case logic decides and raises `Unauthorized`.

Role-based rules are meant to be added as further dependencies on top of
`require_account`, for example a factory that checks `account.kind` or a role, so that
a route asks for the rule instead of checking the account itself.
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

bearer = HTTPBearer(auto_error=False)


def issue_token(account_id: int) -> str:
    """Sign a JWT naming an account.

    Tokens carry no expiry. Raises `ValueError` while no secret key is set.
    """
    if not settings.SECRET_KEY:
        raise ValueError("CADRE_SECRET_KEY is not set")
    claims = {"sub": str(account_id)}
    return jwt.encode(claims, settings.SECRET_KEY, algorithm=ALGORITHM)


def read_token(token: str) -> int:
    """Return the account id a JWT names, or raise `Unauthorized`."""
    if not settings.SECRET_KEY:
        raise Unauthorized("JWTs are not accepted: no secret key is set")
    try:
        claims = jwt.decode(
            token,
            settings.SECRET_KEY,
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
