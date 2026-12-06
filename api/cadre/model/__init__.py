"""The database model: tables on one metadata, and a typed row model per table."""

from cadre.model.base import metadata
from cadre.model.record import Record, record_table
from cadre.model.territory import Level, Status, Territory, territory_table

__all__ = [
    "Level",
    "Record",
    "Status",
    "Territory",
    "metadata",
    "record_table",
    "territory_table",
]
