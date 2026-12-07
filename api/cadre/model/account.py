from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel
from sqlalchemy import CheckConstraint, Column, Integer, Table, Text, text
from sqlalchemy.dialects.postgresql import ARRAY

from cadre.model.base import metadata, timestamp_columns


class AccountKind(StrEnum):
    user = "user"
    job = "job"


account_table = Table(
    "account",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("kind", Text, nullable=False),
    # Who the account is: a job's name or a person's. A label, not a key.
    Column("name", Text, nullable=False),
    Column("email", Text, unique=True),
    # The SHA-256 hex digest of the job secret, never the secret itself; unique, so
    # that a bearer secret resolves to one account through its index.
    Column("secret", Text, unique=True),
    # Role slugs, which `cadre.authz` maps to permissions; there is no roles table.
    # Every account holds at least one, `visitor` when nothing more.
    Column("roles", ARRAY(Text), nullable=False, server_default=text("'{visitor}'")),
    CheckConstraint("cardinality(roles) > 0", name="roles_not_empty"),
    *timestamp_columns(),
)


class Account(BaseModel):
    """One row of the account table: a user or a job, the author of writes.

    It leaves out `secret`, so the account a route is handed cannot leak it.
    """

    id: int
    kind: AccountKind
    name: str
    email: str | None
    roles: list[str]
    created_at: datetime
    updated_at: datetime
