import pytest
from sqlalchemy import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncConnection

from cadre.logic.account import create_account
from cadre.model import AccountKind, account_table


@pytest.mark.asyncio
async def test_every_account_holds_a_role(conn: AsyncConnection) -> None:
    stmt = (
        insert(account_table)
        .values(kind="job", name="job")
        .returning(account_table.c.roles)
    )
    assert (await conn.execute(stmt)).scalar_one() == ["data-viewer"]
    with pytest.raises(IntegrityError):
        await create_account(conn, AccountKind.job, "job", None, [])


@pytest.mark.asyncio
async def test_every_account_has_a_name(conn: AsyncConnection) -> None:
    created, _ = await create_account(
        conn, AccountKind.job, "mysociety-ep", None, ["data-viewer"]
    )
    assert created.name == "mysociety-ep"
    with pytest.raises(IntegrityError):
        await conn.execute(insert(account_table).values(kind="job"))
