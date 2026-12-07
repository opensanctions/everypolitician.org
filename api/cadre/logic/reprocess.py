"""Reprocessing: bring derived state up to date with the clock and with merges.

A write derives its columns from the data and the date as they stand then, and folds
only the tenure it writes; the tasks here catch up with what has moved since, and with
the duplicate tenures a person or position merge leaves behind. `cadre reprocess` runs
them, each called by name.
"""

from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncConnection

from cadre.logic.reconcile import reindex_stale
from cadre.logic.tenure import fold_duplicate_tenures, refresh_tenure_statuses
from cadre.logs import get_logger

log = get_logger(__name__)


async def reprocess(conn: AsyncConnection, now: datetime) -> None:
    """Run every reprocessing task, as of `now`.

    Folding comes first, so the status sweep sees the merged tenures, and the index
    last, so it sees both.
    """
    folded = await fold_duplicate_tenures(conn)
    log.info("Folded duplicate tenures", folded=folded)
    changed = await refresh_tenure_statuses(conn, now)
    log.info("Refreshed tenure statuses", changed=changed)
    indexed = await reindex_stale(conn)
    log.info("Refreshed stale reconcile rows", indexed=indexed)
