from sqlalchemy import Column, Integer, Table

from cadre.model.base import metadata

# One row, id 1. The version moves in the transaction of every policy write, so a
# cache keyed on it is invalidated by regimes, rules, types and territories alike and
# never by persons, positions, bodies or tenures.
world_table = Table(
    "world",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("version", Integer, nullable=False),
)
