"""Reprocessing: bring derived columns up to date with the clock.

A write derives its columns from the data and the date as they stand then; the tasks
here catch up with what has moved since. `cadre reprocess` runs them, each called by
name.
"""

from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncConnection

from cadre.logic.tenure import refresh_tenure_statuses
from cadre.logs import get_logger

log = get_logger(__name__)


async def reprocess(conn: AsyncConnection, now: datetime) -> None:
    """Run every reprocessing task, as of `now`."""
    changed = await refresh_tenure_statuses(conn, now)
    log.info("Refreshed tenure statuses", changed=changed)
