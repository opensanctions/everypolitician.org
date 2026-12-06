import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import Connection

from cadre.db import get_engine
from cadre.model import Base


def diff_model(conn: Connection) -> list[object]:
    context = MigrationContext.configure(conn, opts={"compare_type": True})
    diff: list[object] = compare_metadata(context, Base.metadata)
    return diff


@pytest.mark.asyncio
async def test_migrations_match_the_model() -> None:
    async with get_engine().connect() as conn:
        assert await conn.run_sync(diff_model) == []
