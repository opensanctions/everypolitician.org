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
    # A hash of the secret, never the plain secret.
    Column("secret", Text),
    *timestamp_columns(),
)


class Account(BaseModel):
    """One row of the account table: a user or a job, the author of writes."""

    id: int
    kind: AccountKind
    email: str | None
    secret: str | None
    created_at: datetime
    updated_at: datetime
