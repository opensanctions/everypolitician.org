from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel
from sqlalchemy import Column, Integer, Table, Text

from cadre.model.base import metadata, timestamp_columns


class AccountKind(StrEnum):
    user = "user"
    job = "job"


account_table = Table(
    "account",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("kind", Text, nullable=False),
    Column("email", Text, unique=True),
    # The SHA-256 hex digest of the job secret, never the secret itself; unique, so
    # that a bearer secret resolves to one account through its index.
    Column("secret", Text, unique=True),
    *timestamp_columns(),
)


class Account(BaseModel):
    """One row of the account table: a user or a job, the author of writes.

    It leaves out `secret`, so the account a route is handed cannot leak it.
    """

    id: int
    kind: AccountKind
    email: str | None
    created_at: datetime
    updated_at: datetime
