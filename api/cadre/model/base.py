"""Shared metadata and column factories for every table."""

from datetime import datetime

from sqlalchemy import Column, DateTime, ForeignKey, Integer, MetaData, func

# Named constraints, so that autogenerate can emit a migration that drops them later.
NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}

metadata = MetaData(naming_convention=NAMING_CONVENTION)


def timestamp_columns() -> tuple[Column[datetime], Column[datetime]]:
    """Return fresh `created_at` and `updated_at` columns, set by the database."""
    created_at = Column(
        "created_at", DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at = Column(
        "updated_at",
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )
    return created_at, updated_at


def changed_at_column() -> Column[datetime]:
    """Return a fresh `changed_at` column for resources whose content can change.

    Unlike `updated_at`, which moves on every write, it moves only when a value, a
    record or a fact of the resource actually changes.
    """
    return Column(
        "changed_at", DateTime(timezone=True), nullable=False, server_default=func.now()
    )


def merged_into_column(table_name: str) -> Column[int]:
    """Return a fresh `merged_into_id` column: the tombstone of a merged-away row.

    Set once, never cleared. It cascades on delete so that deleting a survivor takes
    its tombstones along rather than being held back by them.
    """
    return Column(
        "merged_into_id",
        Integer,
        ForeignKey(f"{table_name}.id", ondelete="CASCADE"),
        nullable=True,
    )
