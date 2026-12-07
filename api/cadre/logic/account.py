"""Accounts: the users and jobs that author facts, and the secrets jobs sign in with.

A secret is shown once, when it is made; the account keeps only its SHA-256 digest.
"""

import hashlib
import secrets
from collections.abc import Sequence

from sqlalchemy import insert, select, update
from sqlalchemy.ext.asyncio import AsyncConnection

from cadre.exc import NotFound
from cadre.model import Account, AccountKind, account_table

# Marks a bearer token as a job secret rather than a JWT.
SECRET_PREFIX = "cadre_"


def new_secret() -> str:
    return SECRET_PREFIX + secrets.token_urlsafe(32)


def hash_secret(secret: str) -> str:
    return hashlib.sha256(secret.encode("utf-8")).hexdigest()


async def create_account(
    conn: AsyncConnection,
    kind: AccountKind,
    name: str,
    email: str | None,
    roles: Sequence[str],
) -> tuple[Account, str]:
    """Create an account with a fresh secret; returns it and the plain secret.

    The database refuses an account without a role.
    """
    secret = new_secret()
    stmt = (
        insert(account_table)
        .values(
            kind=kind.value,
            name=name,
            email=email,
            secret=hash_secret(secret),
            roles=list(roles),
        )
        .returning(account_table)
    )
    return Account(**(await conn.execute(stmt)).one()._mapping), secret


async def rotate_secret(conn: AsyncConnection, account_id: int) -> str:
    """Replace an account's secret, so the old one stops working; returns the new."""
    secret = new_secret()
    stmt = (
        update(account_table)
        .where(account_table.c.id == account_id)
        .values(secret=hash_secret(secret))
        .returning(account_table.c.id)
    )
    if (await conn.execute(stmt)).one_or_none() is None:
        raise NotFound(f"No account with id {account_id}")
    return secret


async def set_roles(
    conn: AsyncConnection, account_id: int, roles: Sequence[str]
) -> Account:
    """Replace an account's roles; they apply from its next request on."""
    stmt = (
        update(account_table)
        .where(account_table.c.id == account_id)
        .values(roles=list(roles))
        .returning(account_table)
    )
    row = (await conn.execute(stmt)).one_or_none()
    if row is None:
        raise NotFound(f"No account with id {account_id}")
    return Account(**row._mapping)


async def get_account(conn: AsyncConnection, account_id: int) -> Account | None:
    stmt = select(account_table).where(account_table.c.id == account_id)
    row = (await conn.execute(stmt)).one_or_none()
    return None if row is None else Account(**row._mapping)


async def get_account_by_secret(conn: AsyncConnection, secret: str) -> Account | None:
    digest = hash_secret(secret)
    stmt = select(account_table).where(account_table.c.secret == digest)
    row = (await conn.execute(stmt)).one_or_none()
    return None if row is None else Account(**row._mapping)
