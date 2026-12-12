from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel
from sqlalchemy import Boolean, CheckConstraint, Column, Integer, Table, Text, text
from sqlalchemy.dialects.postgresql import ARRAY

from cadre.model.base import metadata, timestamp_columns

# The role every account holds when it holds nothing more.
DATA_VIEWER = "data-viewer"
# The role that holds every permission, the first user's.
ADMIN = "admin"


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
    # Every account holds at least one, `data-viewer` when nothing more.
    Column(
        "roles", ARRAY(Text), nullable=False, server_default=text("'{data-viewer}'")
    ),
    # A disabled account's credentials are refused; it stays as the author of its writes.
    Column("disabled", Boolean, nullable=False, server_default=text("false")),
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
    disabled: bool
    created_at: datetime
    updated_at: datetime
