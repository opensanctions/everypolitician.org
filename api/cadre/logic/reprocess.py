"""Reprocessing: bring derived state up to date with the clock and with merges.

A write derives its columns from the data and the date as they stand then, and folds
only the tenure it writes; the tasks here catch up with what has moved since, with
the duplicate tenures a person or position merge leaves behind, and with columns
added after the data was written. `cadre reprocess` runs them, each called by name.
The sweeps read every live row of their resource on every run, which a batch command
can afford.
"""

from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncConnection

from cadre.logic.person import repick_persons
from cadre.logic.position import refresh_position_statuses
from cadre.logic.reconcile import reindex_stale
from cadre.logic.removal import refresh_person_statuses
from cadre.logic.tenure import fold_duplicate_tenures, refresh_tenures
from cadre.logs import get_logger

log = get_logger(__name__)


async def reprocess(conn: AsyncConnection, now: datetime) -> None:
    """Run every reprocessing task, as of `now`.

    Persons come first, so the tenure sweep reads their death dates; folding before
    the tenure sweep, so it sees the merged tenures; person statuses after tenures
    and positions, since exposure reads both; the index last, so it sees all.
    """
    await repick_persons(conn)
    log.info("Repicked persons")
    folded = await fold_duplicate_tenures(conn)
    log.info("Folded duplicate tenures", folded=folded)
    changed = await refresh_tenures(conn, now)
    log.info("Refreshed tenures", changed=changed)
    historical = await refresh_position_statuses(conn)
    log.info("Refreshed position statuses", historical=historical)
    statuses, slimmed = await refresh_person_statuses(conn, now.date())
    log.info("Refreshed person statuses", changed=statuses, slimmed=slimmed)
    indexed = await reindex_stale(conn)
    log.info("Refreshed stale reconcile rows", indexed=indexed)
