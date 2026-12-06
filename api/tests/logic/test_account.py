import pytest
from sqlalchemy import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncConnection

from cadre.logic.account import create_account
from cadre.model import AccountKind, account_table


@pytest.mark.asyncio
async def test_every_account_holds_a_role(conn: AsyncConnection) -> None:
    stmt = insert(account_table).values(kind="job").returning(account_table.c.roles)
    assert (await conn.execute(stmt)).scalar_one() == ["visitor"]
    with pytest.raises(IntegrityError):
        await create_account(conn, AccountKind.job, None, [])
