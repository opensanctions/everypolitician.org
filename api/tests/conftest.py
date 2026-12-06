import asyncio
import os
from collections.abc import AsyncIterator, Iterator
from pathlib import Path

os.environ.setdefault("CADRE_DATABASE_URL", "postgresql+asyncpg://localhost/cadre_test")
os.environ.setdefault(
    "CADRE_SECRET_KEY", "test-secret-key-long-enough-for-hs256-signing"
)

import pytest
import pytest_asyncio
from alembic import command
from alembic.config import Config
from httpx2 import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection, create_async_engine

from cadre import settings
from cadre.app import create_app
from cadre.db import get_engine
from cadre.logic.account import create_account
from cadre.logic.regime import write_regime, write_rule
from cadre.logic.territory import write_territory
from cadre.logic.types import write_body_type, write_position_type
from cadre.model import Account, AccountKind, Level, Role, Scope, metadata
from cadre.shapes.common import RecordRef
from cadre.shapes.regime import RegimeWrite, RuleLink, RuleWrite
from cadre.shapes.territory import TerritoryWrite
from cadre.shapes.types import BodyTypeWrite, PositionTypeWrite

ROOT = Path(__file__).parent.parent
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


@pytest_asyncio.fixture
async def conn() -> AsyncIterator[AsyncConnection]:
    async with get_engine().connect() as conn:
        yield conn


@pytest_asyncio.fixture(scope="session")
async def client() -> AsyncIterator[AsyncClient]:
    transport = ASGITransport(app=create_app())
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client


@pytest_asyncio.fixture
async def credentials(conn: AsyncConnection) -> tuple[Account, str]:
    """A job account and its secret, committed so that the API sees them."""
    created = await create_account(conn, AccountKind.job)
    await conn.commit()
    return created


@pytest.fixture
def account(credentials: tuple[Account, str]) -> Account:
    return credentials[0]


@pytest.fixture
def token(credentials: tuple[Account, str]) -> str:
    """The account's job secret, to send as bearer token."""
    return credentials[1]


@pytest_asyncio.fixture
async def seeded(conn: AsyncConnection) -> None:
    """Two regimes, three rules and four position types, one of them linked twice."""
    eu = TerritoryWrite(code="eu", label="EU", level=Level.supranational)
    await write_territory(conn, "rigour", "eu", eu)
    await write_body_type(conn, "government", BodyTypeWrite(label="Government"))
    for code, body_type in [
        ("head_of_state", None),
        ("government.head", "government"),
        ("government.minister", "government"),
        ("government.junior", "government"),
    ]:
        position_type = PositionTypeWrite(
            body_type_code=body_type, role=Role.head, label=code
        )
        await write_position_type(conn, code, position_type)
    issuer = RecordRef(namespace="rigour", key="eu")
    for code in ("A", "B"):
        await write_regime(conn, code, RegimeWrite(label=code, issuer=issuer))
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
        await write_rule(conn, code, data)
    await conn.commit()
