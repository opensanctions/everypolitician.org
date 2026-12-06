import asyncio
import os
from collections.abc import AsyncIterator, Iterator
from pathlib import Path

os.environ.setdefault("CADRE_DATABASE_URL", "postgresql+asyncpg://localhost/cadre_test")

import pytest
import pytest_asyncio
from alembic import command
from alembic.config import Config
from httpx2 import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from cadre import settings
from cadre.app import create_app
from cadre.db import get_sessionmaker
from cadre.model import Base

ROOT = Path(__file__).parent.parent
TABLES = ", ".join(t.name for t in Base.metadata.sorted_tables)


async def reset_schema() -> None:
    engine = create_async_engine(settings.DATABASE_URL)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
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
    async with get_sessionmaker()() as session:
        await session.execute(text(f"TRUNCATE {TABLES} RESTART IDENTITY CASCADE"))
        await session.commit()


@pytest_asyncio.fixture
async def session() -> AsyncIterator[AsyncSession]:
    async with get_sessionmaker()() as session:
        yield session


@pytest_asyncio.fixture(scope="session")
async def client() -> AsyncIterator[AsyncClient]:
    transport = ASGITransport(app=create_app())
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client
