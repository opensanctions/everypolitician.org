"""The database model. Importing the package registers every table on `Base.metadata`."""

from cadre.model.base import Base
from cadre.model.record import Record
from cadre.model.territory import Territory

__all__ = ["Base", "Record", "Territory"]
