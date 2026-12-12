"""Database engine and the per-request connection.

The connection dependency only opens and closes: since FastAPI 0.118 a yield
dependency's exit code runs after the response is sent, so a commit there could not fail
the request. Routes commit explicitly after calling logic; a connection closed without a
commit rolls back.
"""

from collections.abc import AsyncIterator
from functools import cache
from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine, create_async_engine

from cadre import settings


@cache
def get_engine() -> AsyncEngine:
    """Return the process-wide engine, created on first use."""
    return create_async_engine(settings.DATABASE_URL)


async def get_conn() -> AsyncIterator[AsyncConnection]:
    """Yield a connection for one request; its transaction begins on first use."""
    async with get_engine().connect() as conn:
        yield conn


ConnDep = Annotated[AsyncConnection, Depends(get_conn)]
