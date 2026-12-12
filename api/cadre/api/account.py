"""Account routes: admin manages the jobs and users that call the API."""

from fastapi import APIRouter, status

from cadre.api.params import LimitQuery, OffsetQuery, OperationDep
from cadre.auth import AccountDep
from cadre.authz import Action, Resource, requires
from cadre.db import ConnDep
from cadre.exc import NotFound
from cadre.logic import account as logic
from cadre.logic.operation import commit
from cadre.model import Account, AccountKind
from cadre.shapes.account import (
    AccountCreate,
    AccountCreated,
    AccountSecret,
    AccountWrite,
)
from cadre.shapes.common import Page

ACCOUNT_READ = requires(Resource.account, Action.read)
ACCOUNT_WRITE = requires(Resource.account, Action.write)

router = APIRouter(prefix="/accounts", tags=["Accounts"])
me_router = APIRouter(tags=["Accounts"])


@me_router.get(
    "/me",
    summary="Get the calling account",
    description=(
        "The account the call's credential names, with its roles, so a client can "
        "shape itself to what the caller may do. Any account may read its own."
    ),
)
async def get_me(account: AccountDep) -> Account:
    return account


@router.get("", summary="List accounts", dependencies=[ACCOUNT_READ])
async def list_accounts(
    conn: ConnDep, limit: LimitQuery = 100, offset: OffsetQuery = 0
) -> Page[Account]:
    results, total = await logic.list_accounts(conn, limit, offset)
    return Page(results=results, total=total, limit=limit, offset=offset)


@router.post(
    "",
    summary="Create a job account",
    status_code=status.HTTP_201_CREATED,
    dependencies=[ACCOUNT_WRITE],
)
async def create_account(
    conn: ConnDep, op: OperationDep, data: AccountCreate
) -> AccountCreated:
    account, secret = await logic.create_account(
        conn, AccountKind.job, data.name, None, data.roles
    )
    op.touch(Resource.account, account.id)
    await commit(conn, op)
    return AccountCreated(**account.model_dump(), secret=secret)


@router.get("/{account_id}", summary="Get an account", dependencies=[ACCOUNT_READ])
async def get_account(conn: ConnDep, account_id: int) -> Account:
    account = await logic.get_account(conn, account_id)
    if account is None:
        raise NotFound(f"No account with id {account_id}")
    return account


@router.patch(
    "/{account_id}",
    summary="Change an account's roles, or disable it",
    dependencies=[ACCOUNT_WRITE],
)
async def update_account(
    conn: ConnDep, op: OperationDep, account_id: int, data: AccountWrite
) -> Account:
    account, changed = await logic.update_account(
        conn, account_id, roles=data.roles, disabled=data.disabled
    )
    if changed:
        op.touch(Resource.account, account.id)
    await commit(conn, op)
    return account


@router.post(
    "/{account_id}/_rotate",
    summary="Replace an account's secret",
    dependencies=[ACCOUNT_WRITE],
)
async def rotate_secret(
    conn: ConnDep, op: OperationDep, account_id: int
) -> AccountSecret:
    secret = await logic.rotate_secret(conn, account_id)
    op.touch(Resource.account, account_id)
    await commit(conn, op)
    return AccountSecret(secret=secret)
