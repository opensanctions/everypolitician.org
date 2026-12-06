"""Database engine and the per-request session.

The session dependency only opens and closes: since FastAPI 0.118 a yield dependency's
exit code runs after the response is sent, so a commit there could not fail the request.
Routes commit explicitly after calling logic.
"""

from collections.abc import AsyncIterator
from functools import cache
from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from cadre import settings


@cache
def get_engine() -> AsyncEngine:
    """Return the process-wide engine, created on first use."""
    return create_async_engine(settings.DATABASE_URL)


@cache
def get_sessionmaker() -> async_sessionmaker[AsyncSession]:
    """Return the session factory bound to the engine."""
    return async_sessionmaker(get_engine(), expire_on_commit=False)


async def get_session() -> AsyncIterator[AsyncSession]:
    """Yield a session for one request; anything uncommitted is rolled back on close."""
    async with get_sessionmaker()() as session:
        yield session


SessionDep = Annotated[AsyncSession, Depends(get_session)]
