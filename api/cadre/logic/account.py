"""Accounts: the users and jobs that author facts, and the secrets jobs sign in with.

A secret is shown once, when it is made; the account keeps only its SHA-256 digest.
Users get their account on first sign-in through IAP. Every change to who holds admin
runs under one advisory lock, so that two calls cannot both take the last admin away,
nor two first sign-ins both become admin.
"""

import hashlib
import secrets
from collections.abc import Sequence

from sqlalchemy import exists, func, insert, select, update
from sqlalchemy.ext.asyncio import AsyncConnection

from cadre.exc import Conflict, NotFound
from cadre.model import Account, AccountKind, account_table
from cadre.model.account import ADMIN, DATA_VIEWER

# Marks a bearer token as a job secret, for people and secret scanners alike.
SECRET_PREFIX = "cadre_"
# The advisory lock key under which admin is granted or taken away.
ADMIN_LOCK = 0x63616472


def new_secret() -> str:
    return SECRET_PREFIX + secrets.token_urlsafe(32)


def hash_secret(secret: str) -> str:
    return hashlib.sha256(secret.encode("utf-8")).hexdigest()


async def lock_admins(conn: AsyncConnection) -> None:
    await conn.execute(select(func.pg_advisory_xact_lock(ADMIN_LOCK)))


async def has_admin(conn: AsyncConnection, enabled_only: bool) -> bool:
    cond = account_table.c.roles.contains([ADMIN])
    if enabled_only:
        cond = cond & account_table.c.disabled.is_(False)
    return bool(await conn.scalar(select(exists().where(cond))))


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


async def sign_in_user(conn: AsyncConnection, email: str) -> Account:
    """Return the account of a user IAP signed in, creating it on first sight.

    A new user holds `data-viewer`, or `admin` while no account holds it, so that the
    first person to sign in can grant the rest. A user has no secret. A disabled account
    is returned as it is, never re-created.
    """
    account = await get_account_by_email(conn, email)
    if account is not None:
        return account
    await lock_admins(conn)
    # Another first request by the same user may have created it while this one waited.
    account = await get_account_by_email(conn, email)
    if account is None:
        role = DATA_VIEWER if await has_admin(conn, enabled_only=False) else ADMIN
        stmt = (
            insert(account_table)
            .values(kind=AccountKind.user.value, name=email, email=email, roles=[role])
            .returning(account_table)
        )
        account = Account(**(await conn.execute(stmt)).one()._mapping)
    await conn.commit()
    return account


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


async def update_account(
    conn: AsyncConnection,
    account_id: int,
    roles: Sequence[str] | None = None,
    disabled: bool | None = None,
) -> tuple[Account, bool]:
    """Replace an account's roles, or disable or enable it; from its next request on.

    Returns the account and whether anything changed. Refuses a change that would leave
    no enabled admin, so the API cannot lock itself out of account management.
    """
    values: dict[str, object] = {}
    if roles is not None:
        values["roles"] = list(roles)
    if disabled is not None:
        values["disabled"] = disabled
    await lock_admins(conn)
    before = await get_account(conn, account_id)
    if before is None:
        raise NotFound(f"No account with id {account_id}")
    if all(getattr(before, name) == value for name, value in values.items()):
        return before, False
    stmt = (
        update(account_table)
        .where(account_table.c.id == account_id)
        .values(**values)
        .returning(account_table)
    )
    after = Account(**(await conn.execute(stmt)).one()._mapping)
    was_admin = ADMIN in before.roles and not before.disabled
    if was_admin and not await has_admin(conn, enabled_only=True):
        raise Conflict(f"Account {account_id} is the last enabled admin")
    return after, True


async def get_account(conn: AsyncConnection, account_id: int) -> Account | None:
    stmt = select(account_table).where(account_table.c.id == account_id)
    row = (await conn.execute(stmt)).one_or_none()
    return None if row is None else Account(**row._mapping)


async def get_account_by_secret(conn: AsyncConnection, secret: str) -> Account | None:
    digest = hash_secret(secret)
    stmt = select(account_table).where(account_table.c.secret == digest)
    row = (await conn.execute(stmt)).one_or_none()
    return None if row is None else Account(**row._mapping)


async def get_account_by_email(conn: AsyncConnection, email: str) -> Account | None:
    stmt = select(account_table).where(account_table.c.email == email)
    row = (await conn.execute(stmt)).one_or_none()
    return None if row is None else Account(**row._mapping)


async def list_accounts(
    conn: AsyncConnection, limit: int, offset: int
) -> tuple[list[Account], int]:
    """Return one page of accounts in id order, and the total."""
    total = await conn.scalar(select(func.count()).select_from(account_table))
    stmt = (
        select(account_table).order_by(account_table.c.id).limit(limit).offset(offset)
    )
    rows = await conn.execute(stmt)
    return [Account(**row._mapping) for row in rows], total or 0
