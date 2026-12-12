import asyncio
import os
from collections.abc import AsyncIterator, Iterator
from contextlib import AsyncExitStack
from pathlib import Path
from typing import Protocol

os.environ.setdefault("CADRE_DATABASE_URL", "postgresql+asyncpg://localhost/cadre_test")
os.environ.setdefault(
    "CADRE_SECRET_KEY", "test-secret-key-long-enough-for-hs256-signing"
)

import pytest
import pytest_asyncio
from alembic import command
from alembic.config import Config
from fastapi import FastAPI
from httpx2 import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection, create_async_engine

from cadre import settings
from cadre.app import create_app
from cadre.authz import Authz
from cadre.db import get_engine
from cadre.logic.account import create_account
from cadre.logic.operation import Operation
from cadre.logic.regime import write_regime, write_rule
from cadre.logic.territory import write_territory
from cadre.logic.types import write_body_type, write_position_type
from cadre.logic.world import forget_world
from cadre.model import Account, AccountKind, Level, Role, Scope, metadata
from cadre.shapes.common import RecordRef
from cadre.shapes.regime import RegimeWrite, RuleLink, RuleWrite
from cadre.shapes.territory import TerritoryWrite
from cadre.shapes.types import BodyTypeWrite, PositionTypeWrite

ROOT = Path(__file__).parent.parent


class ClientFactory(Protocol):
    async def __call__(self, *roles: str, anonymous: bool = False) -> AsyncClient: ...


TABLES = ", ".join(t.name for t in metadata.sorted_tables)


async def reset_schema() -> None:
    engine = create_async_engine(settings.DATABASE_URL)
    async with engine.begin() as conn:
        await conn.run_sync(metadata.drop_all)
        await conn.execute(text("DROP TABLE IF EXISTS alembic_version"))
    await engine.dispose()


@pytest.fixture(scope="session", autouse=True)
def schema() -> Iterator[None]:
    """Build the test database from the migrations, once per session."""
    asyncio.run(reset_schema())
    config = Config(ROOT / "alembic.ini", toml_file=ROOT / "pyproject.toml")
    command.upgrade(config, "head")
    yield


@pytest_asyncio.fixture(autouse=True)
async def clean_tables() -> AsyncIterator[None]:
    yield
    async with get_engine().begin() as conn:
        await conn.execute(text(f"TRUNCATE {TABLES} RESTART IDENTITY CASCADE"))
    forget_world()


@pytest_asyncio.fixture
async def conn() -> AsyncIterator[AsyncConnection]:
    async with get_engine().connect() as conn:
        yield conn


@pytest.fixture(scope="session")
def app() -> FastAPI:
    return create_app()


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def roles() -> list[str]:
    """The roles of the test's account, and so of the shared client."""
    return ["admin"]


@pytest_asyncio.fixture
async def credentials(conn: AsyncConnection, roles: list[str]) -> tuple[Account, str]:
    """A job account and its secret, committed so that the API sees them."""
    created = await create_account(
        conn, AccountKind.job, "test", None, roles or ["visitor"]
    )
    await conn.commit()
    return created


@pytest.fixture
def account(credentials: tuple[Account, str]) -> Account:
    return credentials[0]


@pytest.fixture
def op(account: Account) -> Operation:
    """A write call by the test's account, for logic called directly."""
    return Operation(account, Authz(account), "test")


@pytest.fixture
def token(credentials: tuple[Account, str]) -> str:
    """The account's job secret, to send as bearer token."""
    return credentials[1]


@pytest_asyncio.fixture
async def client_as(
    app: FastAPI, conn: AsyncConnection
) -> AsyncIterator[ClientFactory]:
    """Make clients that call the API as a new account with the given roles, or none."""
    async with AsyncExitStack() as stack:

        async def make(*roles: str, anonymous: bool = False) -> AsyncClient:
            headers: dict[str, str] = {}
            if not anonymous:
                _, secret = await create_account(
                    conn, AccountKind.job, "test", None, roles or ["visitor"]
                )
                await conn.commit()
                headers = bearer(secret)
            transport = ASGITransport(app=app)
            client = AsyncClient(
                transport=transport, base_url="http://test", headers=headers
            )
            return await stack.enter_async_context(client)

        yield make


@pytest_asyncio.fixture
async def client(app: FastAPI, token: str) -> AsyncIterator[AsyncClient]:
    """A client that calls the API as the test's account, an admin by default."""
    transport = ASGITransport(app=app)
    async with AsyncClient(
        transport=transport, base_url="http://test", headers=bearer(token)
    ) as client:
        yield client


@pytest_asyncio.fixture
async def anonymous_client(client_as: ClientFactory) -> AsyncClient:
    return await client_as(anonymous=True)


@pytest_asyncio.fixture
async def seeded(conn: AsyncConnection, op: Operation) -> None:
    """Two regimes, three rules and four position types, one of them linked twice."""
    eu = TerritoryWrite(code="eu", label="EU", level=Level.supranational)
    await write_territory(conn, "rigour", "eu", eu, op)
    await write_body_type(conn, "government", BodyTypeWrite(label="Government"), op)
    for code, body_type in [
        ("head_of_state", None),
        ("government.head", "government"),
        ("government.minister", "government"),
        ("government.junior", "government"),
    ]:
        position_type = PositionTypeWrite(
            body_type_code=body_type, role=Role.head, label=code
        )
        await write_position_type(conn, code, position_type, op)
    issuer = RecordRef(namespace="rigour", key="eu")
    for code in ("A", "B"):
        await write_regime(conn, code, RegimeWrite(label=code, issuer=issuer), op)
    for code, regime, types in [
        ("A-1", "A", ["head_of_state", "government.head"]),
        ("A-2", "A", ["government.head", "government.minister"]),
        ("B-1", "B", ["government.minister"]),
    ]:
        data = RuleWrite(
            regime_code=regime,
            label=code,
            levels=[Level.national],
            scope=Scope.domestic,
            position_types=[RuleLink(type=t) for t in types],
        )
        await write_rule(conn, code, data, op)
    await conn.commit()
